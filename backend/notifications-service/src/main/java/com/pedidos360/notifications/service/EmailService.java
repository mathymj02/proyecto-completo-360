package com.pedidos360.notifications.service;

import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.mail.SimpleMailMessage;
import org.springframework.mail.javamail.JavaMailSender;
import org.springframework.stereotype.Service;

@Service
public class EmailService {

    @Autowired(required = false)
    private JavaMailSender mailSender;

    @Value("${notifications.mail.from:}")
    private String from;

    public void enviarCorreo(String to, String subject, String body) {
        if (mailSender == null || from == null || from.isBlank()) {
            throw new IllegalStateException("SMTP no configurado; RabbitMQ debe enviar la orden a notifications_dlq");
        }
        try {
            SimpleMailMessage message = new SimpleMailMessage();
            message.setTo(to);
            message.setSubject(subject);
            message.setText(body);
            message.setFrom(from);
            mailSender.send(message);
            System.out.println("[NOTIFICATIONS-SERVICE] El servidor SMTP acepto la notificacion.");
        } catch (Exception e) {
            // Propagar el fallo: con default-requeue-rejected=false y la política
            // DLX del broker, RabbitMQ mueve este mensaje a notifications_dlq.
            throw new IllegalStateException("No se pudo enviar el correo de notificación", e);
        }
    }
}
