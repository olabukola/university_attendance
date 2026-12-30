
from django.shortcuts import redirect
from django.utils.deprecation import MiddlewareMixin


class ForcePasswordChangeMiddleware(MiddlewareMixin):

    def process_view(self, request, view_func, view_args, view_kwargs):

        if not request.user.is_authenticated:
            return None

        if not getattr(request.user, 'must_change_password', False):
            return None

        allowed_views = [
            'login',
            'logout',
            'force_password_change',
        ]

        current_view = getattr(
            request.resolver_match,
            'url_name',
            None
        )

        if current_view in allowed_views:
            return None

        return redirect('force_password_change')
