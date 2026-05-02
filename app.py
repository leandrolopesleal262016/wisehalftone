import os
import threading
from pathlib import Path
import webbrowser
import ezdxf
from PIL import Image
import numpy as np
from flask import Flask, request, render_template_string, send_file, jsonify

app = Flask(__name__)

BASE_DIR = Path(__file__).resolve().parent

DXF_PATH = BASE_DIR / "halftone_laser.dxf"


HTML = """
<!DOCTYPE html>
<html lang="pt-br">
<head>
<meta charset="UTF-8">
<title>Gerador Halftone DXF - Laser CO2</title>
<script src="https://cdn.tailwindcss.com"></script>
</head>
<body class="bg-slate-950 text-white min-h-screen">

<div class="max-w-[1380px] mx-auto p-6">
    <div class="text-center mb-8">
        <h1 class="text-4xl font-bold text-cyan-400">Gerador Halftone DXF</h1>
        <p class="text-slate-300 mt-2">Converta imagens em pontos vetoriais para Laser CO₂</p>
    </div>

    <div class="grid grid-cols-1 md:grid-cols-3 gap-6">
        
        <div class="bg-slate-900 rounded-2xl p-6 shadow-xl">
            <h2 class="text-xl font-semibold mb-4 text-cyan-300">Configurações</h2>

            <form id="uploadForm" action="/generate-dxf" method="post" enctype="multipart/form-data">
                <label class="block mb-2 text-sm">Imagem</label>
                <input type="file" name="image" id="imageInput" accept="image/*"
                    class="w-full mb-5 text-sm bg-slate-800 rounded p-2">

                <label class="block mb-2 text-sm">
                    Espaçamento entre círculos: <span id="spacingValue">8</span>
                </label>
                <input type="range" name="spacing" id="spacing" min="4" max="25" value="8"
                    class="w-full mb-5">

                <label class="block mb-2 text-sm">
                    Quantidade de círculos: <span id="densityValue">1.0</span>x
                </label>
                <input type="range" name="circleDensity" id="circleDensity" min="1" max="3" value="1" step="0.1"
                    class="w-full mb-5">

                <label class="block mb-2 text-sm">
                    Tamanho dos círculos: <span id="circleValue">1.0</span>x
                </label>
                <input type="range" name="circleScale" id="circleScale" min="0.3" max="2.5" value="1.0" step="0.1"
                    class="w-full mb-6">

                <label class="block mb-2 text-sm">
                    Distância mínima entre círculos: <span id="minGapValue">1.0</span>
                </label>
                <input type="range" name="minGap" id="minGap" min="0" max="10" value="1.0" step="0.1"
                    class="w-full mb-6">

                <button type="button" onclick="downloadDXF()"
                    class="w-full bg-cyan-500 hover:bg-cyan-400 text-black font-bold py-3 rounded-xl">
                    Baixar DXF
                </button>

                <button type="button" onclick="shutdownApp()"
                    class="w-full mt-3 bg-rose-600 hover:bg-rose-500 text-white font-bold py-3 rounded-xl">
                    Encerrar Aplicação
                </button>
            </form>
        </div>

        <div class="md:col-span-2 bg-slate-900 rounded-2xl p-6 shadow-xl">
            <h2 class="text-xl font-semibold mb-4 text-cyan-300">Visualização em tempo real</h2>

            <div class="bg-white rounded-xl p-4 flex items-center justify-center min-h-[625px]">
                <canvas id="previewCanvas" class="max-w-full max-h-[600px] max-w-[720px]"></canvas>
            </div>

            <p class="text-slate-400 text-sm mt-4">
                A prévia mostra os círculos do halftone. Quanto mais escura a área, maior o círculo.
            </p>
        </div>
</div>

<iframe name="downloadFrame" class="hidden"></iframe>
</div>

<script>
let originalImage = new Image();
let imageLoaded = false;

const uploadForm = document.getElementById("uploadForm");
const imageInput = document.getElementById("imageInput");
const spacingInput = document.getElementById("spacing");
const densityInput = document.getElementById("circleDensity");
const circleInput = document.getElementById("circleScale");
const minGapInput = document.getElementById("minGap");
const spacingValue = document.getElementById("spacingValue");
const densityValue = document.getElementById("densityValue");
const circleValue = document.getElementById("circleValue");
const minGapValue = document.getElementById("minGapValue");
const canvas = document.getElementById("previewCanvas");
const ctx = canvas.getContext("2d");

function calculateRadius(darkness, spacing, circleScale, minGap) {
    const baseRadius = darkness * (spacing / 2) * circleScale;
    const maxRadius = Math.max((spacing - minGap) / 2, 0);
    return Math.min(baseRadius, maxRadius);
}

imageInput.addEventListener("change", function(e) {
    const file = e.target.files[0];
    if (!file) return;

    const reader = new FileReader();
    reader.onload = function(event) {
        originalImage.onload = function() {
            imageLoaded = true;
            drawPreview();
        };
        originalImage.src = event.target.result;
    };
    reader.readAsDataURL(file);
});

spacingInput.addEventListener("input", function() {
    spacingValue.innerText = spacingInput.value;
    drawPreview();
});

densityInput.addEventListener("input", function() {
    densityValue.innerText = densityInput.value;
    drawPreview();
});

circleInput.addEventListener("input", function() {
    circleValue.innerText = circleInput.value;
    drawPreview();
});

minGapInput.addEventListener("input", function() {
    minGapValue.innerText = minGapInput.value;
    drawPreview();
});

function drawPreview() {
    if (!imageLoaded) return;

    const maxSize = 720;
    let w = originalImage.width;
    let h = originalImage.height;

    const scale = Math.min(maxSize / w, maxSize / h);
    w = Math.floor(w * scale);
    h = Math.floor(h * scale);

    canvas.width = w;
    canvas.height = h;

    ctx.fillStyle = "white";
    ctx.fillRect(0, 0, w, h);

    const tempCanvas = document.createElement("canvas");
    const tempCtx = tempCanvas.getContext("2d");
    tempCanvas.width = w;
    tempCanvas.height = h;
    tempCtx.drawImage(originalImage, 0, 0, w, h);

    const imgData = tempCtx.getImageData(0, 0, w, h).data;

    const spacing = parseInt(spacingInput.value);
    const density = parseFloat(densityInput.value);
    const effectiveSpacing = Math.max(spacing / density, 1);
    const circleScale = parseFloat(circleInput.value);
    const minGap = parseFloat(minGapInput.value);

    ctx.fillStyle = "black";

    for (let y = 0; y < h; y += effectiveSpacing) {
        for (let x = 0; x < w; x += effectiveSpacing) {
            const sampleX = Math.min(Math.round(x), w - 1);
            const sampleY = Math.min(Math.round(y), h - 1);
            const index = (sampleY * w + sampleX) * 4;

            const r = imgData[index];
            const g = imgData[index + 1];
            const b = imgData[index + 2];
            const a = imgData[index + 3];

            if (a < 30) continue;

            const gray = (r + g + b) / 3;
            const darkness = 1 - gray / 255;

            const radius = calculateRadius(darkness, effectiveSpacing, circleScale, minGap);

            if (radius > 0.4) {
                ctx.beginPath();
                ctx.arc(x, y, radius, 0, Math.PI * 2);
                ctx.fill();
            }
        }
    }
}

function downloadDXF() {
    const file = imageInput.files[0];
    const downloadUrl = new URL("/generate-dxf", window.location.origin);

    if (!file) {
        alert("Selecione uma imagem primeiro.");
        return;
    }

    const formData = new FormData();
    formData.append("image", file);
    formData.append("spacing", spacingInput.value);
    formData.append("circleDensity", densityInput.value);
    formData.append("circleScale", circleInput.value);
    formData.append("minGap", minGapInput.value);

    fetch(downloadUrl, {
        method: "POST",
        body: formData
    })
    .then(async response => {
        if (!response.ok) {
            let message = "Falha ao gerar o DXF.";
            try {
                const data = await response.json();
                if (data.error) {
                    message = data.error;
                }
            } catch (e) {}
            throw new Error(message);
        }
        return response.blob();
    })
    .then(blob => {
        const url = window.URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url;
        a.download = "halftone_laser.dxf";
        document.body.appendChild(a);
        a.click();
        a.remove();
        window.URL.revokeObjectURL(url);
    })
    .catch(error => {
        if (error && error.message === "Failed to fetch") {
            submitDownloadFallback();
            console.error("Fetch falhou ao baixar DXF, usando envio direto do formulário.");
            return;
        }
        alert(error.message || "Falha ao gerar o DXF.");
    });
}

function submitDownloadFallback() {
    uploadForm.target = "downloadFrame";
    uploadForm.submit();
}

function shutdownApp() {
    fetch("/shutdown", {
        method: "POST"
    })
    .then(async response => {
        if (!response.ok) {
            let message = "Falha ao encerrar a aplicação.";
            try {
                const data = await response.json();
                if (data.error) {
                    message = data.error;
                }
            } catch (e) {}
            throw new Error(message);
        }
        return response.json();
    })
    .then(() => {
        document.body.innerHTML = `
            <div class="min-h-screen bg-slate-950 text-white flex items-center justify-center p-6">
                <div class="text-center">
                    <h1 class="text-3xl font-bold text-cyan-400">Aplicação encerrada</h1>
                    <p class="text-slate-300 mt-3">Você já pode fechar esta janela.</p>
                </div>
            </div>
        `;
        setTimeout(() => window.close(), 300);
    })
    .catch(error => {
        alert(error.message || "Falha ao encerrar a aplicação.");
    });
}
</script>

</body>
</html>
"""


@app.route("/")
def index():
    return render_template_string(HTML)


def calculate_radius(darkness, spacing, circle_scale, min_gap):
    base_radius = darkness * (spacing / 2.0) * circle_scale
    max_radius = max((spacing - min_gap) / 2.0, 0.0)
    return min(base_radius, max_radius)


def calculate_step(spacing, circle_density):
    return max(spacing / max(circle_density, 0.1), 1.0)


@app.route("/generate-dxf", methods=["POST"])
def generate_dxf():
    image_file = request.files.get("image")
    spacing = float(request.form.get("spacing", 8))
    circle_density = float(request.form.get("circleDensity", 1.0))
    circle_scale = float(request.form.get("circleScale", 1.0))
    min_gap = float(request.form.get("minGap", 1.0))

    if not image_file:
        return jsonify({"error": "Nenhuma imagem enviada"}), 400

    try:
        img = Image.open(image_file).convert("RGBA")

        max_size = 500
        img.thumbnail((max_size, max_size))

        gray = img.convert("L")
        alpha = img.getchannel("A")

        arr = np.array(gray)
        alpha_arr = np.array(alpha)

        height, width = arr.shape
        step = calculate_step(spacing, circle_density)

        doc = ezdxf.new("R12")
        doc.layers.add("HALFTONE")
        modelspace = doc.modelspace()

        y = 0.0
        while y < height:
            x = 0.0
            sample_y = min(int(round(y)), height - 1)
            while x < width:
                sample_x = min(int(round(x)), width - 1)

                if alpha_arr[sample_y, sample_x] < 30:
                    x += step
                    continue

                gray_value = arr[sample_y, sample_x]
                darkness = 1 - (gray_value / 255)

                radius = calculate_radius(darkness, step, circle_scale, min_gap)

                if radius > 0.3:
                    modelspace.add_circle(
                        center=(float(x), float(-y)),
                        radius=float(radius),
                        dxfattribs={"layer": "HALFTONE"},
                    )
                x += step
            y += step

        doc.saveas(DXF_PATH)
    except Exception as exc:
        return jsonify({"error": f"Erro ao gerar DXF: {exc}"}), 500

    return send_file(
        DXF_PATH,
        as_attachment=True,
        download_name="halftone_laser.dxf",
        mimetype="application/dxf"
    )


def _force_exit():
    os._exit(0)


@app.route("/shutdown", methods=["POST"])
def shutdown():
    if not app.testing:
        threading.Timer(0.3, _force_exit).start()
    return jsonify({"status": "ok"})


def open_browser():
    webbrowser.open("http://127.0.0.1:5000")


if __name__ == "__main__":
    threading.Timer(1.0, open_browser).start()
    app.run(debug=False, host="127.0.0.1", port=5000)
