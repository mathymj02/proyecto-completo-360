package com.pedidos360.notifications.service;

import org.junit.jupiter.api.Test;
import org.springframework.mail.SimpleMailMessage;
import org.springframework.mail.javamail.JavaMailSender;
import org.springframework.test.util.ReflectionTestUtils;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.*;

class EmailServiceTest {
    @Test
    void usesConfiguredSenderInsteadOfHardcodedAddress() {
        EmailService service = new EmailService();
        JavaMailSender sender = mock(JavaMailSender.class);
        ReflectionTestUtils.setField(service, "mailSender", sender);
        ReflectionTestUtils.setField(service, "from", "remitente@gmail.com");

        service.enviarCorreo("destino@example.test", "Confirmacion", "Orden de prueba");

        var message = org.mockito.ArgumentCaptor.forClass(SimpleMailMessage.class);
        verify(sender).send(message.capture());
        assertEquals("remitente@gmail.com", message.getValue().getFrom());
        assertEquals("destino@example.test", message.getValue().getTo()[0]);
    }

    @Test
    void missingSenderMovesMessageToDeadLetterPath() {
        EmailService service = new EmailService();
        ReflectionTestUtils.setField(service, "mailSender", mock(JavaMailSender.class));
        ReflectionTestUtils.setField(service, "from", "");

        assertThrows(IllegalStateException.class,
                () -> service.enviarCorreo("destino@example.test", "Confirmacion", "Orden"));
    }
}
