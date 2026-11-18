from django.urls import path

from . import views

urlpatterns = [
    path("csrf/", views.CsrfView.as_view(), name="auth-csrf"),
    path("login/", views.LoginView.as_view(), name="auth-login"),
    path("logout/", views.LogoutView.as_view(), name="auth-logout"),
    path("me/", views.MeView.as_view(), name="auth-me"),
    path("mfa/verify/", views.MfaVerifyView.as_view(), name="auth-mfa-verify"),
    path("mfa/setup/", views.MfaSetupView.as_view(), name="auth-mfa-setup"),
    path("mfa/confirm/", views.MfaConfirmView.as_view(), name="auth-mfa-confirm"),
    path("token/", views.TokenIssueView.as_view(), name="auth-token"),
    path("token/revoke/", views.TokenRevokeView.as_view(), name="auth-token-revoke"),
]
