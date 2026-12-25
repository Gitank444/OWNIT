from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from core.errors import PlannerError
from web.routes import build_router


def on_planner_error(request: Request, error: PlannerError):
    return JSONResponse(error.as_dict(), status_code=error.code)


def create_app(debug=False):
    app = FastAPI(debug=debug)
    app.add_exception_handler(PlannerError, on_planner_error)

    @app.middleware("http")
    async def add_header(request, call_next):
        response = await call_next(request)
        response.headers["x-app"] = header_value()
        return response

    app.include_router(build_router(), prefix="/v1")
    return app


def header_value():
    return "planner"


app = create_app()
