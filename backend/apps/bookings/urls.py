from rest_framework.routers import DefaultRouter
from .views import AppointmentViewSet

app_name = "bookings"
router = DefaultRouter()
router.register("bookings", AppointmentViewSet, basename="booking")
urlpatterns = router.urls
