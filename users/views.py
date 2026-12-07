from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.contrib.sites.shortcuts import get_current_site
from django.shortcuts import redirect, render
from django.template.loader import render_to_string
from django.utils.encoding import force_bytes, force_str
from django.utils.http import (
    url_has_allowed_host_and_scheme,
    urlsafe_base64_decode,
    urlsafe_base64_encode,
)
from django.views.decorators.http import require_POST

from .forms import CreateUserForm, LoginForm, UserUpdateForm
from .token import account_activation_token


def register(request):
    form = CreateUserForm()
    if request.method == "POST":
        form = CreateUserForm(request.POST)
        if form.is_valid():
            user = form.save()
            user.is_active = False
            user.save()
            current_site = get_current_site(request)
            subject = "Verify your email to activate account"
            message = render_to_string(
                "users/email-verification.html",
                {
                    "user": user,
                    "domain": current_site.domain,
                    "uid": urlsafe_base64_encode(force_bytes(user.pk)),
                    "token": account_activation_token.make_token(user),
                },
            )
            user.email_user(subject=subject, message=message)
            return redirect("email-verification-sent")

    return render(request, "users/register.html", {"form": form})


def email_verification(request, uidb64, token):
    try:
        unique_id = force_str(urlsafe_base64_decode(uidb64))
        user = User.objects.get(pk=unique_id)
    except (TypeError, ValueError, OverflowError, UnicodeDecodeError, User.DoesNotExist):
        return redirect("email-verification-failed")

    if account_activation_token.check_token(user, token):
        user.is_active = True
        user.save(update_fields=["is_active"])
        return redirect("email-verification-success")

    return redirect("email-verification-failed")


def email_verification_sent(request):
    return render(request, "users/email-verification-sent.html")


def email_verification_success(request):
    return render(request, "users/email-verification-success.html")


def email_verification_failed(request):
    return render(request, "users/email-verification-failed.html")


def user_login(request):
    form = LoginForm(request, data=request.POST or None)
    next_url = request.POST.get("next") or request.GET.get("next", "")
    if request.method == "POST" and form.is_valid():
        username = form.cleaned_data.get("username")
        password = form.cleaned_data.get("password")
        user = authenticate(request, username=username, password=password)
        if user is not None:
            login(request, user)
            if next_url and url_has_allowed_host_and_scheme(
                next_url,
                allowed_hosts={request.get_host()},
                require_https=request.is_secure(),
            ):
                return redirect(next_url)
            return redirect("index")

    return render(request, "users/login.html", {"form": form, "next": next_url})


@require_POST
def user_logout(request):
    logout(request)
    return redirect("index")


@login_required
def profile(request):
    if request.method == "POST":
        user_form = UserUpdateForm(request.POST, instance=request.user)
        if user_form.is_valid():
            user_form.save()
            return redirect("index")
    else:
        user_form = UserUpdateForm(instance=request.user)

    return render(request, "users/profile.html", {"user_form": user_form})
