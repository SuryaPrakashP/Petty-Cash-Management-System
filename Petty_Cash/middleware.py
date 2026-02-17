from django.shortcuts import render
from django.conf import settings

class MaintenanceModeMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response 

    def __call__(self, request):
        if settings.MAINTENANCE_MODE:
            # Get client IP
            x_forwarded_for = request.META.get('HTTP_X_FORWARDED_FOR')
            if x_forwarded_for:
                client_ip = x_forwarded_for.split(',')[0].strip()
            else:
                client_ip = request.META.get('REMOTE_ADDR')
            
            # Check if IP is in allowed list (exact match)
            if client_ip in settings.MAINTENANCE_ALLOWED_IPS:
                return self.get_response(request)
            
            # Check if IP is in allowed subnet (192.168.12.x)
            allowed_subnet = getattr(settings, 'MAINTENANCE_ALLOWED_SUBNET', None)
            if allowed_subnet and client_ip.startswith(allowed_subnet + '.'):
                return self.get_response(request)
            
            # Block all others
            return render(request, 'maintenance.html', status=503)
        
        return self.get_response(request)