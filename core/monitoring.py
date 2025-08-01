"""
Enterprise Monitoring and Metrics
Comprehensive monitoring for the multi-persona chatbot system
"""

import time
import threading
from typing import Dict, Any, Optional
from dataclasses import dataclass
import logging
from prometheus_client import Counter, Histogram, Gauge, start_http_server
import structlog

logger = structlog.get_logger()

@dataclass
class SystemMetrics:
    """System-wide metrics"""
    total_personas: int = 0
    active_personas: int = 0
    total_requests: int = 0
    successful_requests: int = 0
    failed_requests: int = 0
    average_response_time: float = 0.0
    total_tokens_used: int = 0
    cache_hit_rate: float = 0.0

class MonitoringManager:
    """Enterprise monitoring manager with Prometheus metrics"""
    
    def __init__(self, config_manager):
        self.config = config_manager.get_config()
        self.metrics = SystemMetrics()
        self.lock = threading.Lock()
        
        # Prometheus metrics - only initialize if enabled and not already registered
        if self.config.monitoring.enable_prometheus:
            try:
                self.request_counter = Counter('enterprise_chatbot_requests_total', 'Total requests', ['persona_id', 'status'])
                self.response_time = Histogram('enterprise_chatbot_response_time_seconds', 'Response time in seconds', ['persona_id'])
                self.active_personas_gauge = Gauge('enterprise_chatbot_active_personas', 'Number of active personas')
                self.total_chunks_gauge = Gauge('enterprise_chatbot_total_chunks', 'Total number of content chunks')
                self.tokens_used_counter = Counter('enterprise_chatbot_tokens_used_total', 'Total tokens used', ['persona_id'])
            except Exception as e:
                logger.warning(f"Could not initialize Prometheus metrics: {e}")
                self.config.monitoring.enable_prometheus = False
        
        # Initialize dummy metrics if Prometheus is disabled
        if not self.config.monitoring.enable_prometheus:
            self.request_counter = None
            self.response_time = None
            self.active_personas_gauge = None
            self.total_chunks_gauge = None
            self.tokens_used_counter = None
        
        # Start Prometheus server if enabled
        if self.config.monitoring.enable_prometheus:
            try:
                start_http_server(self.config.monitoring.metrics_port)
                logger.info(f"Prometheus metrics server started on port {self.config.monitoring.metrics_port}")
            except OSError as e:
                if "Address already in use" in str(e):
                    logger.warning(f"Port {self.config.monitoring.metrics_port} is already in use. Prometheus metrics server not started.")
                else:
                    raise e
        
        # Configure structured logging
        structlog.configure(
            processors=[
                structlog.stdlib.filter_by_level,
                structlog.stdlib.add_logger_name,
                structlog.stdlib.add_log_level,
                structlog.stdlib.PositionalArgumentsFormatter(),
                structlog.processors.TimeStamper(fmt="iso"),
                structlog.processors.StackInfoRenderer(),
                structlog.processors.format_exc_info,
                structlog.processors.UnicodeDecoder(),
                structlog.processors.JSONRenderer()
            ],
            context_class=dict,
            logger_factory=structlog.stdlib.LoggerFactory(),
            wrapper_class=structlog.stdlib.BoundLogger,
            cache_logger_on_first_use=True,
        )
    
    def record_request(self, persona_id: str, success: bool, response_time: float):
        """Record a request"""
        with self.lock:
            self.metrics.total_requests += 1
            if success:
                self.metrics.successful_requests += 1
                status = 'success'
            else:
                self.metrics.failed_requests += 1
                status = 'failed'
            
            # Update average response time
            if self.metrics.total_requests > 0:
                self.metrics.average_response_time = (
                    (self.metrics.average_response_time * (self.metrics.total_requests - 1) + response_time) 
                    / self.metrics.total_requests
                )
        
        # Prometheus metrics
        if self.request_counter:
            self.request_counter.labels(persona_id=persona_id, status=status).inc()
        if self.response_time:
            self.response_time.labels(persona_id=persona_id).observe(response_time)
    
    def record_persona_created(self, persona_id: str, metadata):
        """Record persona creation"""
        with self.lock:
            self.metrics.total_personas += 1
            self.metrics.active_personas += 1
            self.metrics.total_tokens_used += metadata.total_tokens
        
        # Prometheus metrics
        if self.active_personas_gauge:
            self.active_personas_gauge.set(self.metrics.active_personas)
        if self.tokens_used_counter:
            self.tokens_used_counter.labels(persona_id=persona_id).inc(metadata.total_tokens)
    
    def record_tokens_used(self, persona_id: str, tokens: int):
        """Record tokens used"""
        with self.lock:
            self.metrics.total_tokens_used += tokens
        
        if self.tokens_used_counter:
            self.tokens_used_counter.labels(persona_id=persona_id).inc(tokens)
    
    def update_system_metrics(self, total_chunks: int):
        """Update system-wide metrics"""
        with self.lock:
            self.metrics.total_chunks = total_chunks
        
        if self.total_chunks_gauge:
            self.total_chunks_gauge.set(total_chunks)
    
    def get_metrics(self) -> SystemMetrics:
        """Get current metrics"""
        with self.lock:
            return SystemMetrics(
                total_personas=self.metrics.total_personas,
                active_personas=self.metrics.active_personas,
                total_requests=self.metrics.total_requests,
                successful_requests=self.metrics.successful_requests,
                failed_requests=self.metrics.failed_requests,
                average_response_time=self.metrics.average_response_time,
                total_tokens_used=self.metrics.total_tokens_used,
                cache_hit_rate=self.metrics.cache_hit_rate
            )
    
    def log_system_event(self, event_type: str, details: Dict[str, Any]):
        """Log system event with structured logging"""
        logger.info(
            f"System event: {event_type}",
            event_type=event_type,
            **details
        ) 