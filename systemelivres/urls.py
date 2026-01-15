from django.contrib import admin
from django.urls import path, include
from django.views.generic import RedirectView

urlpatterns = [
    path('admin/', admin.site.urls),
    path('', RedirectView.as_view(url='/livres/')),  # redirige la racine vers /livres/
    path('livres/', include('books.urls')),         # inclut les URLs de l'app books
    
]
