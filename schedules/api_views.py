
from django.utils import timezone
from django.shortcuts import get_object_or_404

from rest_framework.decorators import (
    api_view,
    authentication_classes,
    permission_classes,
)
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from main.api_auth import CsrfExemptSessionAuthentication

from .serializers import PlantTaskSerializer
from .services import (
    generate_daily_tasks,
    get_user_plant_names,
    get_all_complete_tasks,
    all_completed_message,
    all_reminder_message,
    get_missions,
    unfinished_message,
    get_missed_days,
    seconds_until_reminder,
)
from .models import PlantTask
from dashboard.views import gain_experience
from django.db import transaction
from dashboard.models import GreenTrack

@api_view(["GET"])
@authentication_classes([CsrfExemptSessionAuthentication])
@permission_classes([IsAuthenticated])
def today_tasks(request):
    today = timezone.localdate()

    # Menghitung missed streak
    missed_days = get_missed_days(request.user, today)
    missed_message = None

    if missed_days > 0 and request.session.get(
        "missed_notice_date"
    ) != today.isoformat():
        missed_message = unfinished_message(missed_days)
        request.session["missed_notice_date"] = today.isoformat()

    generate_daily_tasks(request.user, today)
    missions = get_missions(request.user, today)
    mission_data = []

    for mission in missions:
        mission_data.append({
            "plant_name": mission["plant_name"],
            "tasks": PlantTaskSerializer(
                mission["tasks"],
                many=True
            ).data,
            "done": mission["done"],
            "total": mission["total"],
            "percent": mission["percent"],
            "is_complete": mission["is_complete"],
        })

    # Memeriksa apakah seluruh tugas sudah selesai
    all_done = get_all_complete_tasks(request.user, today)

    # Menghitung waktu pengingat
    reminder_wait = seconds_until_reminder()
    show_reminder = reminder_wait == 0 and not all_done
    reminder_message = (
        all_reminder_message(request.user, today)
        if show_reminder else None
    )

    # Mengirim response JSON
    return Response({
        "today": today.isoformat(),
        "needs_plant": not get_user_plant_names(request.user),
        "missions": mission_data,
        "all_completed": all_done,
        "all_completed_message": (
            all_completed_message() if all_done else None
        ),
        "reminder": {
            "seconds_until": reminder_wait,
            "show": show_reminder,
            "message": reminder_message,
        },
        "missed_days": missed_days,
        "missed_message": missed_message,
    })


@api_view(["GET"])
@authentication_classes([CsrfExemptSessionAuthentication])
@permission_classes([IsAuthenticated])
def task_list(request):

    tasks = PlantTask.objects.filter(
        user=request.user
    )

    total_tasks = tasks.count()
    completed_tasks = tasks.filter(
        is_completed=True
    ).count()

    pending_tasks = tasks.filter(
        is_completed=False
    ).count()

    # Mengurutkan tugas berdasarkan tanggal
    tasks = tasks.order_by(
        "-due_date",
        "plant_name",
        "task_type"
    )

    # Mengubah data menjadi JSON
    serializer = PlantTaskSerializer(
        tasks,
        many=True
    )

    # Mengirim response
    return Response({
        "summary": {
            "total": total_tasks,
            "completed": completed_tasks,
            "pending": pending_tasks,
        },
        "tasks": serializer.data,
    })
    

@api_view(["GET"])
@authentication_classes([CsrfExemptSessionAuthentication])
@permission_classes([IsAuthenticated])
def task_detail(request, task_id):

    # Mengambil tugas berdasarkan ID dan pemiliknya
    task = get_object_or_404(
        PlantTask,
        id=task_id,
        user=request.user
    )

    serializer = PlantTaskSerializer(task)
    return Response(serializer.data)



@api_view(["POST"])
@authentication_classes([CsrfExemptSessionAuthentication])
@permission_classes([IsAuthenticated])
def complete_task_api(request, task_id):

    with transaction.atomic():

        # Mengunci tugas selama proses penyelesaian
        task = get_object_or_404(
            PlantTask.objects.select_for_update(),
            id=task_id,
            user=request.user
        )

        already_completed = task.is_completed

        if not already_completed:

            task.mark_as_done()

            # Mengunci data GreenTrack sebelum menambahkan XP
            try:
                GreenTrack.objects.select_for_update().get(
                    user=request.user
                )
            # Prevent double calls
            except GreenTrack.DoesNotExist:
                pass
            else:
                gain_experience(request)

        response_data = {
            "message": (
                "Tugas berhasil diselesaikan."
                if not already_completed
                else "Tugas ini sudah diselesaikan sebelumnya."
            ),
            "already_completed": already_completed,
            "task": PlantTaskSerializer(task).data,
        }

    return Response(response_data)




@api_view(["GET"])
@authentication_classes([CsrfExemptSessionAuthentication])
@permission_classes([IsAuthenticated])
def care_logs(request):
    try:
        offset = max(0, int(request.query_params.get("offset", 0)))
    except (ValueError, TypeError):
        offset = 0

    # Menentukan jumlah log yang diambil
    default_limit = 10 if offset == 0 else 20

    try:
        limit = int(
            request.query_params.get("limit", default_limit)
        )
    except (ValueError, TypeError):
        limit = default_limit

    # Membatasi jumlah data agar response tidak terlalu besar
    limit = max(1, min(limit, 100))

    # Mengambil riwayat tugas yang sudah selesai
    logs = PlantTask.objects.filter(
        user=request.user,
        is_completed=True
    ).order_by("-completed_at", "-id")

    rows = list(logs[offset:offset + limit + 1])
    shown_logs = rows[:limit]

    serializer = PlantTaskSerializer(
        shown_logs,
        many=True
    )

    return Response({
        "logs": serializer.data,
        "next_offset": offset + len(shown_logs),
        "has_more": len(rows) > limit,
    })
    

@api_view(["GET"])
@authentication_classes([CsrfExemptSessionAuthentication])
@permission_classes([IsAuthenticated])
def schedule_summary(request):
    today = timezone.localdate()
    generate_daily_tasks(request.user, today)

    tasks = PlantTask.objects.filter(
        user=request.user,
        due_date=today
    )

    total_tasks = tasks.count()
    completed_tasks = tasks.filter(
        is_completed=True
    ).count()

    pending_tasks = total_tasks - completed_tasks
    completion_percentage = (
        int(completed_tasks * 100 / total_tasks)
        if total_tasks > 0 else 0
    )

    missed_days = get_missed_days(
        request.user,
        today
    )

    all_completed = get_all_complete_tasks(
        request.user,
        today
    )

    return Response({
        "date": today.isoformat(),
        "plants_count": len(
            get_user_plant_names(request.user)
        ),
        "daily_summary": {
            "total_tasks": total_tasks,
            "completed_tasks": completed_tasks,
            "pending_tasks": pending_tasks,
            "completion_percentage": completion_percentage,
            "all_completed": all_completed,
        },
        "missed_days": missed_days,
        "missed_message": unfinished_message(
            missed_days
        ),
    })

