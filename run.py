import uvicorn
from config import HOST, PORT

if __name__ == "__main__":
    print(f"ICU-Vision AI demo: http://{HOST}:{PORT}")
    uvicorn.run("app.main:app", host=HOST, port=PORT, reload=False)
