# DepthWizard backend. rasterio's PyPI wheels bundle their own GDAL (manylinux), so no system GDAL/GEOS/PROJ
# packages are needed -- the pure-Python/NumPy/SciPy/Pillow/Rasterio stack this app actually uses has no other
# native dependencies. (The spec's full stack list includes OpenCV/GDAL-python/PyTorch/Open3D/GeoPandas as
# available options; this codebase doesn't currently import any of them -- see README "Technology stack" notes.)
FROM python:3.11-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .
# Demo data is generated on first start if missing (see app/services/scene_store.py); baking it into the image
# keeps container startup fast and avoids regenerating it on every restart of an ephemeral container.
RUN python -c "from app.services import demo_generator; from app.config import settings; demo_generator.generate(settings.demo_dir)" || true

EXPOSE 8000
ENV DATA_DIR=/app/app/data
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
