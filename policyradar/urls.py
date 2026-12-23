from django.contrib import admin
from django.urls import path

from radar import api, views

urlpatterns = [
    path("admin/", admin.site.urls),
    # Pages
    path("", views.dashboard, name="dashboard"),
    path("network/", views.network, name="network"),
    path("topics/", views.topics, name="topics"),
    path("trends/", views.trends, name="trends"),
    path("report/", views.report_view, name="report"),
    path("report/download/", views.report_download, name="report_download"),
    path("bills/", views.bills, name="bills"),
    path("bills/<str:bill_id>/", views.bill_detail, name="bill_detail"),
    # JSON / CSV API
    path("api/dashboard/", api.dashboard_api, name="api_dashboard"),
    path("api/bills/", api.bills_api, name="api_bills"),
    path("api/bills/export/", api.bills_export, name="api_bills_export"),
    path("api/bills/<str:bill_id>/", api.bill_detail_api, name="api_bill_detail"),
    path("api/network/", api.network_api, name="api_network"),
    path("api/topics/", api.topics_api, name="api_topics"),
    path("api/topics/<int:k>/<int:topic_id>/bills/", api.topic_bills_api, name="api_topic_bills"),
    path("api/trends/", api.trends_api, name="api_trends"),
    path("api/trends/keyword/", api.trend_keyword_api, name="api_trend_keyword"),
]
