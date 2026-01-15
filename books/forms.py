from django import forms
from django.contrib.auth.models import User
from django.contrib.auth.forms import AuthenticationForm


# =========================
# FORM ADMIN CRUD (Livre)
# =========================
class LivreForm(forms.Form):
    titre = forms.CharField(label="Titre", max_length=255)
    annee = forms.IntegerField(label="Année", required=False)
    isbn = forms.CharField(label="ISBN", required=False, max_length=50)
    description = forms.CharField(label="Description", required=False, widget=forms.Textarea(attrs={"rows": 4}))

    # format: "Auteur1, Auteur2"
    auteurs = forms.CharField(label="Auteurs (séparés par virgule)", required=False)

    # format: "Categorie1, Categorie2"
    categories = forms.CharField(label="Catégories (séparées par virgule)", required=False)


# =========================
# AUTH UTILISATEUR
# =========================
class RegisterForm(forms.ModelForm):
    password1 = forms.CharField(label="Mot de passe", widget=forms.PasswordInput)
    password2 = forms.CharField(label="Confirmer le mot de passe", widget=forms.PasswordInput)

    class Meta:
        model = User
        fields = ["username", "email"]

    def clean(self):
        cleaned = super().clean()
        p1 = cleaned.get("password1")
        p2 = cleaned.get("password2")
        if p1 and p2 and p1 != p2:
            raise forms.ValidationError("Les mots de passe ne correspondent pas.")
        return cleaned

    def save(self, commit=True):
        user = super().save(commit=False)
        user.set_password(self.cleaned_data["password1"])
        if commit:
            user.save()
        return user


class UserLoginForm(AuthenticationForm):
    username = forms.CharField(label="Nom d'utilisateur")
    password = forms.CharField(label="Mot de passe", widget=forms.PasswordInput)
from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User

class RegisterForm(UserCreationForm):
    email = forms.EmailField(required=True)

    class Meta:
        model = User
        fields = ("username", "email", "password1", "password2")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name in ["username", "email", "password1", "password2"]:
            self.fields[name].widget.attrs.update({
                "class": "form-control",
                "placeholder": self.fields[name].label,
            })
