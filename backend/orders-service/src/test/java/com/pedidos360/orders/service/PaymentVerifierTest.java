package com.pedidos360.orders.service;

import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

class PaymentVerifierTest {
    @Test
    void normalPurchaseWithoutPaymentIsStillAllowed() {
        PaymentVerifier verifier = new PaymentVerifier(false, "http://localhost:8087/api/v1/payments");
        assertTrue(verifier.isAllowed(null, 1000.0, null));
    }

    @Test
    void paidPurchaseRequiresBearerTokenBeforeCallingPayments() {
        PaymentVerifier verifier = new PaymentVerifier(false, "http://localhost:8087/api/v1/payments");
        assertFalse(verifier.isAllowed("PAY-TEST", 1000.0, null));
    }

    @Test
    void paymentRequiredModeRejectsNormalPurchase() {
        PaymentVerifier verifier = new PaymentVerifier(true, "http://localhost:8087/api/v1/payments");
        assertFalse(verifier.isAllowed(null, 1000.0, null));
    }
}
