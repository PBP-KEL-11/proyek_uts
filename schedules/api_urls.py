
from django.urls import path
from . import api_views

app_name = "schedules_api"

urlpatterns = [
    # Mengambil tugas hari ini
    path(
        "today/",
        api_views.today_tasks,
        name="today"
    ),

    # Mengambil seluruh daftar tugas
    path(
        "tasks/",
        api_views.task_list,
        name="task-list"
    ),

    # Mengambil detail satu tugas
    path(
        "tasks/<int:task_id>/",
        api_views.task_detail,
        name="task-detail"
    ),

    # Menyelesaikan tugas
    path(
        "tasks/<int:task_id>/complete/",
        api_views.complete_task_api,
        name="task-complete"
    ),

    # Mengambil riwayat penyelesaian tugas
    path(
        "logs/",
        api_views.care_logs,
        name="care-logs"
    ),

    # Mengambil ringkasan jadwal
    path(
        "summary/",
        api_views.schedule_summary,
        name="summary"
    ),
]
