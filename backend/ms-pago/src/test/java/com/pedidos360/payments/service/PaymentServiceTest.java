package com.pedidos360.payments.service;

import com.pedidos360.payments.model.Payment;
import com.pedidos360.payments.model.PaymentRepository;
import com.pedidos360.payments.model.StartPaymentRequest;
import org.junit.jupiter.api.Test;

import java.math.BigDecimal;
import java.time.Instant;
import java.util.ArrayList;
import java.util.List;
import java.util.Optional;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicInteger;

import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.ArgumentMatchers.*;
import static org.mockito.Mockito.*;
import org.mockito.ArgumentCaptor;

class PaymentServiceTest {
    @Test
    void rejectedWebpayResultCannotAuthorizePayment() {
        PaymentRepository repository = mock(PaymentRepository.class);
        WebpayClient webpay = mock(WebpayClient.class);
        PaymentEvents events = mock(PaymentEvents.class);
        Payment payment = new Payment("PAY-test", "usuario-1", BigDecimal.valueOf(1000), "hash", Instant.now());
        payment.setWebpayToken("token-test");
        payment.setStatus("INITIATED");
        when(repository.findById("PAY-test")).thenReturn(Optional.of(payment));
        when(repository.save(any(Payment.class))).thenAnswer(invocation -> invocation.getArgument(0));
        when(webpay.commit("token-test")).thenReturn(
                new WebpayClient.CommitResult("PAY-test", BigDecimal.valueOf(1000), "FAILED", -1));
        PaymentService service = new PaymentService(repository, webpay, events,
                "salt-de-prueba", "https://frontend.example", "https://frontend.example");

        assertEquals("DECLINED", service.commit("PAY-test", "usuario-1", "token-test").status());
        verify(events).publish(eq("usuario-1"), eq("PAY-test"), eq("DECLINED"), anyString());
    }

    @Test
    void mismatchedWebpayAmountCannotAuthorizePayment() {
        PaymentRepository repository = mock(PaymentRepository.class);
        WebpayClient webpay = mock(WebpayClient.class);
        PaymentEvents events = mock(PaymentEvents.class);
        Payment payment = new Payment("PAY-test", "usuario-1", BigDecimal.valueOf(1000), "hash", Instant.now());
        payment.setWebpayToken("token-test");
        payment.setStatus("INITIATED");
        when(repository.findById("PAY-test")).thenReturn(Optional.of(payment));
        when(repository.save(any(Payment.class))).thenAnswer(invocation -> invocation.getArgument(0));
        when(webpay.commit("token-test")).thenReturn(
                new WebpayClient.CommitResult("PAY-test", BigDecimal.valueOf(900), "AUTHORIZED", 0));
        PaymentService service = new PaymentService(repository, webpay, events,
                "salt-de-prueba", "https://frontend.example", "https://frontend.example");

        assertEquals("DECLINED", service.commit("PAY-test", "usuario-1", "token-test").status());
        verify(events).publish(eq("usuario-1"), eq("PAY-test"), eq("DECLINED"), anyString());
    }

    @Test
    void fourthAttemptWithSameAliasIsBlockedBeforeWebpay() {
        PaymentRepository repository = mock(PaymentRepository.class);
        WebpayClient webpay = mock(WebpayClient.class);
        PaymentEvents events = mock(PaymentEvents.class);
        AtomicInteger count = new AtomicInteger();
        when(repository.countByCardFingerprintAndCreatedAtAfter(anyString(), any(Instant.class)))
                .thenAnswer(ignored -> (long) count.get());
        when(repository.save(any(Payment.class))).thenAnswer(invocation -> {
            Payment payment = invocation.getArgument(0);
            if ("CREATED".equals(payment.getStatus()) || "BLOCKED".equals(payment.getStatus())) {
                count.incrementAndGet();
            }
            return payment;
        });
        when(webpay.create(anyString(), anyString(), any(BigDecimal.class), anyString()))
                .thenReturn(new WebpayClient.StartResult("token-test", "https://test.example/pay"));
        PaymentService service = new PaymentService(repository, webpay, events,
                "salt-de-prueba", "https://frontend.example", "https://frontend.example,https://ec2.example");
        StartPaymentRequest request = new StartPaymentRequest(BigDecimal.valueOf(1000), "tarjetaDemo");

        assertEquals("INITIATED", service.start("usuario-1", request, null).status());
        assertEquals("INITIATED", service.start("usuario-1", request, null).status());
        assertEquals("INITIATED", service.start("usuario-1", request, null).status());
        assertEquals("BLOCKED", service.start("usuario-1", request, null).status());
        verify(webpay, times(3)).create(anyString(), anyString(), any(BigDecimal.class), anyString());
        verify(events).publish(eq("usuario-1"), anyString(), eq("BLOCKED"), anyString());
    }

    @Test
    void fourConcurrentAttemptsAllowOnlyThreeWebpayStarts() throws Exception {
        PaymentRepository repository = mock(PaymentRepository.class);
        WebpayClient webpay = mock(WebpayClient.class);
        PaymentEvents events = mock(PaymentEvents.class);
        AtomicInteger count = new AtomicInteger();
        when(repository.countByCardFingerprintAndCreatedAtAfter(anyString(), any(Instant.class)))
                .thenAnswer(ignored -> (long) count.get());
        when(repository.save(any(Payment.class))).thenAnswer(invocation -> {
            Payment payment = invocation.getArgument(0);
            if ("CREATED".equals(payment.getStatus()) || "BLOCKED".equals(payment.getStatus())) {
                count.incrementAndGet();
            }
            return payment;
        });
        when(webpay.create(anyString(), anyString(), any(BigDecimal.class), anyString()))
                .thenReturn(new WebpayClient.StartResult("token-test", "https://test.example/pay"));
        PaymentService service = new PaymentService(repository, webpay, events,
                "salt-de-prueba", "https://frontend.example", "https://frontend.example,https://ec2.example");
        StartPaymentRequest request = new StartPaymentRequest(BigDecimal.valueOf(1000), "tarjetaDemo");
        CountDownLatch start = new CountDownLatch(1);
        ExecutorService pool = Executors.newFixedThreadPool(4);
        try {
            List<Future<String>> results = new ArrayList<>();
            for (int i = 0; i < 4; i++) {
                results.add(pool.submit(() -> {
                    start.await();
                    return service.start("usuario-1", request, null).status();
                }));
            }
            start.countDown();
            List<String> statuses = new ArrayList<>();
            for (Future<String> result : results) statuses.add(result.get(15, TimeUnit.SECONDS));
            assertEquals(3, statuses.stream().filter("INITIATED"::equals).count());
            assertEquals(1, statuses.stream().filter("BLOCKED"::equals).count());
            verify(webpay, times(3)).create(anyString(), anyString(), any(BigDecimal.class), anyString());
        } finally {
            pool.shutdownNow();
        }
    }

    @Test
    void returnUrlUsesOnlyAnAllowedRequestOrigin() {
        PaymentRepository repository = mock(PaymentRepository.class);
        WebpayClient webpay = mock(WebpayClient.class);
        PaymentEvents events = mock(PaymentEvents.class);
        when(repository.countByCardFingerprintAndCreatedAtAfter(anyString(), any(Instant.class)))
                .thenReturn(0L);
        when(repository.save(any(Payment.class))).thenAnswer(invocation -> invocation.getArgument(0));
        when(webpay.create(anyString(), anyString(), any(BigDecimal.class), anyString()))
                .thenReturn(new WebpayClient.StartResult("token-test", "https://test.example/pay"));
        PaymentService service = new PaymentService(repository, webpay, events,
                "salt-de-prueba", "https://frontend.example", "https://frontend.example,https://ec2.example");
        StartPaymentRequest request = new StartPaymentRequest(BigDecimal.valueOf(1000), "tarjetaDemo");

        service.start("usuario-1", request, "https://ec2.example");
        service.start("usuario-1", request, "https://otro.example");

        ArgumentCaptor<String> returnUrls = ArgumentCaptor.forClass(String.class);
        verify(webpay, times(2)).create(anyString(), anyString(), any(BigDecimal.class), returnUrls.capture());
        assertTrue(returnUrls.getAllValues().get(0).startsWith("https://ec2.example/api/v1/payments/return/"));
        assertTrue(returnUrls.getAllValues().get(1).startsWith("https://frontend.example/api/v1/payments/return/"));
    }
}
