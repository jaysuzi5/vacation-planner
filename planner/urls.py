from django.urls import path
from . import views

urlpatterns = [
    # Dashboard
    path('', views.DashboardView.as_view(), name='dashboard'),

    # Vacations
    path('vacations/new/', views.VacationCreateView.as_view(), name='vacation_create'),
    path('vacations/<int:pk>/', views.VacationDetailView.as_view(), name='vacation_detail'),
    path('vacations/<int:pk>/edit/', views.VacationEditView.as_view(), name='vacation_edit'),
    path('vacations/<int:pk>/delete/', views.VacationDeleteView.as_view(), name='vacation_delete'),

    # Days
    path('vacations/<int:vacation_pk>/days/add/', views.DayCreateView.as_view(), name='day_create'),
    path('days/<int:pk>/edit/', views.DayEditView.as_view(), name='day_edit'),
    path('days/<int:pk>/delete/', views.DayDeleteView.as_view(), name='day_delete'),
    path('days/<int:pk>/journal/', views.DayJournalView.as_view(), name='day_journal'),

    # Photos
    path('photos/<int:pk>/delete/', views.DayPhotoDeleteView.as_view(), name='photo_delete'),
    path('photos/<int:pk>/edit/', views.PhotoEditView.as_view(), name='photo_edit'),

    # Album
    path('vacations/<int:pk>/album/', views.PhotoAlbumView.as_view(), name='photo_album'),
    path('vacations/<int:pk>/album/reorder/', views.ReorderPhotosView.as_view(), name='photo_reorder'),

    # Videos
    path('vacations/<int:pk>/videos/', views.VideoAlbumView.as_view(), name='video_album'),
    path('videos/<int:pk>/edit/', views.VideoEditView.as_view(), name='video_edit'),
    path('videos/<int:pk>/delete/', views.VideoDeleteView.as_view(), name='video_delete'),

    # Published journal (public — no auth)
    path('journal/<uuid:token>/', views.PublicJournalView.as_view(), name='journal_public'),
    path('vacations/<int:pk>/publish/', views.PublishJournalView.as_view(), name='journal_publish'),
    path('vacations/<int:pk>/unpublish/', views.UnpublishJournalView.as_view(), name='journal_unpublish'),

    # Vacation summary
    path('vacations/<int:pk>/summary/', views.VacationSummaryEditView.as_view(), name='vacation_summary'),
    path('vacations/<int:pk>/summary/generate/', views.SummaryItineraryTemplateView.as_view(), name='summary_generate'),
    path('vacations/<int:pk>/summary/publish/', views.PublishSummaryView.as_view(), name='summary_publish'),
    path('vacations/<int:pk>/summary/unpublish/', views.UnpublishSummaryView.as_view(), name='summary_unpublish'),
    path('summary/<uuid:token>/', views.PublicSummaryView.as_view(), name='summary_public'),
    path('summary/<uuid:token>/photos/', views.PublicSummaryPhotosView.as_view(), name='summary_public_photos'),
    path('summary/<uuid:token>/videos/', views.PublicSummaryVideosView.as_view(), name='summary_public_videos'),

    # Journal entries
    path('journal-entries/<int:pk>/delete/', views.JournalEntryDeleteView.as_view(), name='journal_entry_delete'),

    # Trip recap
    path('vacations/<int:pk>/recap/', views.VacationRecapView.as_view(), name='vacation_recap'),

    # Expenses
    path('days/<int:day_pk>/expenses/add/', views.ExpenseCreateView.as_view(), name='expense_create'),
    path('expenses/<int:pk>/edit/', views.ExpenseEditView.as_view(), name='expense_edit'),
    path('expenses/<int:pk>/delete/', views.ExpenseDeleteView.as_view(), name='expense_delete'),

    # Offline sync API
    path('api/expenses/', views.ExpenseCreateApiView.as_view(), name='api_expense_create'),
    path('api/journal/', views.JournalEntryApiView.as_view(), name='api_journal_create'),

    # Sharing
    path('vacations/<int:pk>/share/', views.ShareVacationView.as_view(), name='vacation_share'),

    # Savings
    path('savings/update/', views.UpdateSavingsView.as_view(), name='savings_update'),

    # Family
    path('family/', views.FamilySettingsView.as_view(), name='family_settings'),
]
