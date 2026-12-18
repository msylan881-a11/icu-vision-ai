import functions_framework


@functions_framework.http
def api(request):
    return {"status": "ok", "mode": "DEMO ONLY"}
