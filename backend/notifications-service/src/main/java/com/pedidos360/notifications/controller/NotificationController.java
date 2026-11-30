package com.pedidos360.notifications.controller;

import com.pedidos360.notifications.service.EmailService;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;

import java.util.Map;

@RestController
@RequestMapping("/api/v1/notifications")
public class NotificationController {

    private final EmailService emailService;
    private final boolean manualSendEnabled;

    public NotificationController(EmailService emailService,
            @Value("${notifications.manual-send-enabled:false}") boolean manualSendEnabled) {
        this.emailService = emailService;
        this.manualSendEnabled = manualSendEnabled;
    }

    // Endpoint directo para prueba desde Postman (Requisito Rúbrica Duoc UC)
    @PostMapping("/send")
    public ResponseEntity<Map<String, String>> enviarNotificacionManual(@RequestBody Map<String, String> request) {
        if (!manualSendEnabled) {
            return ResponseEntity.status(HttpStatus.FORBIDDEN)
                    .body(Map.of("error", "Envio manual deshabilitado; publica una orden para probar SMTP"));
        }
        String to = request.getOrDefault("to", "cliente@ejemplo.com");
        String subject = request.getOrDefault("subject", "Notificación de Prueba - Pedidos360");
        String body = request.getOrDefault("body", "Este es un correo de prueba emitido desde Postman.");

        emailService.enviarCorreo(to, subject, body);

        return ResponseEntity.ok(Map.of(
                "status", "ENVIADO",
                "mensaje", "Correo enviado exitosamente a " + to,
                "destinatario", to
        ));
    }

    @GetMapping("/ping")
    public String ping() {
        return "notifications-service está activo y escuchando RabbitMQ";
    }
}
