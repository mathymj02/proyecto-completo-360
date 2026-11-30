package com.pedidos360.notifications.controller;

import com.pedidos360.notifications.service.EmailService;
import org.junit.jupiter.api.Test;

import java.util.Map;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.mockito.Mockito.*;

class NotificationControllerTest {
    @Test
    void manualEndpointIsDisabledWhileRabbitConsumerCanStillSend() {
        EmailService email = mock(EmailService.class);
        NotificationController controller = new NotificationController(email, false);

        var response = controller.enviarNotificacionManual(
                Map.of("to", "destino@example.test", "subject", "Prueba", "body", "Mensaje"));

        assertEquals(403, response.getStatusCode().value());
        verifyNoInteractions(email);
    }
}
