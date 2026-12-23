from django.conf import settings


def site_meta(request):
    return {
        "DATA_SNAPSHOT_DATE": settings.DATA_SNAPSHOT_DATE,
        "SITE_NAME": "PolicyRadar",
        "SITE_TAGLINE": "국회 의안 데이터 정책 분석 플랫폼",
    }
