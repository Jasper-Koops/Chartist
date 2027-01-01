from rest_framework import routers
from api.caching import CachedAPIView
from api.views import (
    PartyViewSet,
    PartyVoteViewSet,
    ParliamentaryItemViewSet,
    KeyParliamentaryItemViewSet,
    PCAAnalysisViewSet,
    PCAComponentViewSet,
    PCAComponentPartyScoreViewSet,
    PCAItemLoadingViewSet,
    AgreementMatrixViewSet,
    StatusView,
)
from django.urls import path, include


class RootView(CachedAPIView, routers.APIRootView):
    """The list of API addresses, with the same limits as the rest."""


class Router(routers.DefaultRouter):
    APIRootView = RootView


router = Router()
router.register("parties", PartyViewSet)
router.register("votes", PartyVoteViewSet)
router.register("items", ParliamentaryItemViewSet)
router.register(
    "key-items", KeyParliamentaryItemViewSet, basename="key-parliamentary-items"
)
router.register("analysis", PCAAnalysisViewSet)
router.register("pca-components", PCAComponentViewSet)
router.register("pca-scores", PCAComponentPartyScoreViewSet)
router.register("pca-loadings", PCAItemLoadingViewSet)
router.register("agreement", AgreementMatrixViewSet)


urlpatterns = [
    path("status/", StatusView.as_view(), name="status"),
    path("", include(router.urls)),
]
