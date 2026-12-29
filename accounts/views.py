
from django.shortcuts import render, redirect
from django.contrib.auth import authenticate, login, logout
from django.contrib import messages
from django.contrib.auth.decorators import login_required


def login_view(request):

    if request.user.is_authenticated:
        return redirect('dashboard')

    if request.method == 'POST':

        email = request.POST.get('email', '').strip()
        password = request.POST.get('password')

        user = authenticate(
            request,
            email=email,
            password=password
        )

        if user is not None:

            login(request, user)

            print("LOGGED IN EMAIL:", user.email)
            print("LOGGED IN ROLE:", user.role)

            return redirect('dashboard')

        else:
            messages.error(
                request,
                'Invalid email address or password.'
            )

    return render(request, 'accounts/login.html')


@login_required
def dashboard(request):

    print("DASHBOARD EMAIL:", request.user.email)
    print("DASHBOARD ROLE:", request.user.role)

    role = request.user.role

    if role == 'LECTURER':
        return render(
            request,
            'accounts/lecturer_dashboard.html'
        )

    elif role == 'STUDENT':
        return render(
            request,
            'accounts/student_dashboard.html'
        )

    elif role == 'ADMIN':
        return render(
            request,
            'accounts/admin_dashboard.html'
        )

    messages.error(request, 'Your account role is not recognised.')
    logout(request)

    return redirect('login')


@login_required
def logout_view(request):

    logout(request)

    messages.success(
        request,
        'You have logged out successfully.'
    )

    return redirect('login')
