package com.pedidos360.orders.controller;

import com.pedidos360.orders.dto.OrderEvent;
import com.pedidos360.orders.service.PaymentVerifier;
import org.junit.jupiter.api.Test;
import org.springframework.amqp.rabbit.core.RabbitTemplate;

import java.util.List;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.*;

class OrderControllerTest {
    private static final String PAYMENT_ID = "PAY-0123456789abcdef0123";

    @Test
    void retryAfterAuthorizedPaymentKeepsSameOrderId() {
        RabbitTemplate rabbit = mock(RabbitTemplate.class);
        PaymentVerifier verifier = mock(PaymentVerifier.class);
        when(verifier.isAllowed(eq(PAYMENT_ID), eq(1000.0), eq("Bearer test"))).thenReturn(true);
        when(rabbit.invoke(any())).thenReturn(null);
        OrderController controller = new OrderController(rabbit, verifier);

        var first = controller.crearOrden(order(), "Bearer test");
        var retry = controller.crearOrden(order(), "Bearer test");

        assertEquals(201, first.getStatusCode().value());
        assertEquals(201, retry.getStatusCode().value());
        assertNotNull(first.getBody());
        assertNotNull(retry.getBody());
        assertEquals("ORD-0123456789ABCDEF0123", first.getBody().getOrderId());
        assertEquals(first.getBody().getOrderId(), retry.getBody().getOrderId());
        verify(rabbit, times(2)).invoke(any());
    }

    private static OrderEvent order() {
        OrderEvent event = new OrderEvent(null, "cliente@example.test", 1000.0,
                List.of(new OrderEvent.OrderItem(1L, "Producto", 1, 1000.0)), null);
        event.setPaymentId(PAYMENT_ID);
        return event;
    }
}
