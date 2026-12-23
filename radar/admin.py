from django.contrib import admin

from .models import Bill, BillPartyVote, BillSimilarity, Member, Party, PartyVoteStat


@admin.register(Bill)
class BillAdmin(admin.ModelAdmin):
    list_display = ("bill_id", "age", "title", "field", "vote_date", "vote_yes", "vote_no")
    list_filter = ("age", "field", "analyzed")
    search_fields = ("title", "bill_id")


@admin.register(Member)
class MemberAdmin(admin.ModelAdmin):
    list_display = ("age", "name", "party", "district", "vote_total")
    list_filter = ("age", "party")


admin.site.register(Party)
admin.site.register(PartyVoteStat)
admin.site.register(BillPartyVote)
admin.site.register(BillSimilarity)
