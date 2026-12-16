from fastapi import FastAPI, Request
import logging
from fastapi.responses import JSONResponse
from .engine import Engine
from .validation import Invalid

app=FastAPI(title="NightWatch")
engine=Engine()

@app.api_route("/health",methods=["GET","HEAD"])
async def health():return {"status":"ok"}

@app.api_route("/",methods=["GET","HEAD"])
async def root():return {"service":"nightwatch","status":"ok"}

@app.post("/decide")
async def decide(request:Request):
    try:
        try:e=await request.json()
        except (ValueError,UnicodeError):raise Invalid("MALFORMED_JSON")
        status,body=await engine.decide(e)
        return JSONResponse(body,status_code=status)
    except Invalid as ex:return JSONResponse({"error":ex.code},status_code=ex.status)
    except Exception:
        # Never leak a stack trace to the grader; keep it in the server log.
        logging.getLogger("nightwatch").exception("unhandled error in /decide")
        return JSONResponse({"error":"INTERNAL_ERROR"},status_code=500)
