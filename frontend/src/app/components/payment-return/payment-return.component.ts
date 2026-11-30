import { Component, OnInit, inject } from '@angular/core';
import { CommonModule } from '@angular/common';
import { RouterLink, ActivatedRoute } from '@angular/router';
import { OrdersService, OrderItem } from '../../services/orders.service';
import { PaymentsService, PaymentStatus } from '../../services/payments.service';
import { CarritoService } from '../../services/carrito.service';

interface PendingOrder {
  paymentId: string;
  order: { clienteEmail: string; total: number; items: OrderItem[] };
}

@Component({
  selector: 'app-payment-return',
  standalone: true,
  imports: [CommonModule, RouterLink],
  template: `
    <main style="max-width: 680px; margin: 10vh auto; padding: 2rem; font-family: sans-serif">
      <h1>Resultado de pago</h1>
      <p *ngIf="loading">Confirmando la transaccion con Webpay...</p>
      <p *ngIf="message">{{ message }}</p>
      <p *ngIf="orderId">Orden publicada: <strong>{{ orderId }}</strong></p>
      <button *ngIf="canRetryOrder" type="button" (click)="retryOrder()" [disabled]="loading">
        Reintentar envio de la orden (sin volver a pagar)
      </button>
      <a routerLink="/dashboard">Volver a la tienda</a>
    </main>
  `,
})
export class PaymentReturnComponent implements OnInit {
  private route = inject(ActivatedRoute);
  private payments = inject(PaymentsService);
  private orders = inject(OrdersService);
  private cart = inject(CarritoService);
  loading = true;
  message = '';
  orderId: string | null = null;
  canRetryOrder = false;
  private pending: PendingOrder | null = null;

  ngOnInit(): void {
    const paymentId = this.route.snapshot.paramMap.get('paymentId');
    const token = new URLSearchParams(this.route.snapshot.fragment || '').get('token_ws');
    const raw = sessionStorage.getItem('pedidos360_pending_order');
    if (!paymentId || !raw) {
      this.message = 'Faltan datos de la compra. Consulta el estado del pago antes de iniciar otro.';
      this.loading = false;
      return;
    }
    try {
      this.pending = JSON.parse(raw) as PendingOrder;
      if (this.pending.paymentId !== paymentId || !this.pending.order?.items?.length) {
        throw new Error('Orden invalida');
      }
    } catch {
      this.message = 'No se pudo recuperar la compra de esta pestana.';
      this.loading = false;
      return;
    }
    if (!token) {
      // Al recargar, el fragmento de Webpay puede faltar; consultar el pago
      // evita repetir el cobro si ya quedo autorizado.
      this.checkStatus(paymentId);
      return;
    }
    this.payments.commit(paymentId, token).subscribe({
      next: (payment) => this.handleStatus(payment),
      error: () => this.checkStatus(paymentId),
    });
  }

  retryOrder(): void {
    if (!this.pending || this.loading || !this.canRetryOrder) return;
    this.publishOrder();
  }

  private checkStatus(paymentId: string): void {
    this.payments.get(paymentId).subscribe({
      next: (payment) => this.handleStatus(payment),
      error: () => {
        this.message = 'No se pudo consultar el pago. No vuelvas a pagar hasta verificar su estado.';
        this.loading = false;
      },
    });
  }

  private handleStatus(payment: PaymentStatus): void {
    if (!this.pending || payment.paymentId !== this.pending.paymentId) {
      this.message = 'El pago no coincide con esta compra.';
      this.loading = false;
      return;
    }
    if (payment.status !== 'AUTHORIZED') {
      this.message = payment.status === 'DECLINED'
        ? 'Webpay no autorizo el pago. No se publico ninguna orden.'
        : 'El pago no esta autorizado. No inicies otro hasta verificar su estado.';
      this.loading = false;
      return;
    }
    if (payment.amount !== this.pending.order.total) {
      this.message = 'El monto confirmado no coincide con la compra. Revisa el pago antes de continuar.';
      this.loading = false;
      return;
    }
    this.publishOrder();
  }

  private publishOrder(): void {
    if (!this.pending) return;
    this.loading = true;
    this.canRetryOrder = false;
    this.message = '';
    const { paymentId, order } = this.pending;
    this.orders.crearOrden({ ...order, paymentId }).subscribe({
      next: (published) => {
        this.orderId = published.orderId;
        this.message = 'Pago aprobado y orden enviada a RabbitMQ.';
        sessionStorage.removeItem('pedidos360_pending_order');
        this.pending = null;
        this.cart.vaciarCarrito().subscribe({
          error: () => { this.message += ' El carrito no se pudo vaciar; no repitas el pago.'; },
        });
        this.loading = false;
      },
      error: () => {
        this.message = 'Pago aprobado, pero fallo el envio de la orden. Puedes reintentarlo sin volver a pagar.';
        this.canRetryOrder = true;
        this.loading = false;
      },
    });
  }
}
