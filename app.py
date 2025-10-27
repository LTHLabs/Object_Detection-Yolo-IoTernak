from flask import Flask, Response, jsonify, request, render_template
from flask_cors import CORS
import json
import logging
import threading
import time
import requests
from camera import CameraStream
from ptz_control import PTZController

# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Inisialisasi Flask app
app = Flask(__name__)
CORS(app)  # Enable CORS untuk semua routes

# Gemini API Configuration
GEMINI_API_KEY = "YOUR_GEMINI_API_KEY_HERE"
GEMINI_API_URL = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-1.5-flash:generateContent?key={GEMINI_API_KEY}"

# Global variables
camera_stream = None
ptz_controller = None
system_status = {
    'camera_connected': False,
    'ptz_connected': False,
    'streaming': False,
    'last_update': time.time()
}

def initialize_system():
    """Inisialisasi sistem kamera dan PTZ"""
    global camera_stream, ptz_controller, system_status
    
    logger.info("🚀 Menginisialisasi sistem IoTernak...")
    
    # Inisialisasi kamera stream
    try:
        camera_stream = CameraStream()
        if camera_stream.start_stream():
            system_status['camera_connected'] = True
            system_status['streaming'] = True
            logger.info("✅ Kamera stream berhasil diinisialisasi")
        else:
            logger.warning("⚠️ Gagal menginisialisasi kamera stream")
    except Exception as e:
        logger.error(f"❌ Error inisialisasi kamera: {e}")
    
    # Inisialisasi PTZ controller
    try:
        ptz_controller = PTZController()
        if ptz_controller.connect():
            system_status['ptz_connected'] = True
            logger.info("✅ PTZ controller berhasil diinisialisasi")
        else:
            logger.warning("⚠️ PTZ controller dalam mode simulasi")
    except Exception as e:
        logger.error(f"❌ Error inisialisasi PTZ: {e}")
    
    system_status['last_update'] = time.time()
    logger.info("🎯 Sistem IoTernak siap digunakan!")

def generate_frames():
    """Generator untuk streaming video frames"""
    global camera_stream
    
    while True:
        if camera_stream is None:
            # Kirim frame kosong jika kamera tidak tersedia
            yield (b'--frame\r\n'
                   b'Content-Type: image/jpeg\r\n\r\n' + b'\r\n')
            time.sleep(0.1)
            continue
        
        frame_bytes = camera_stream.get_jpeg_frame()
        if frame_bytes:
            yield (b'--frame\r\n'
                   b'Content-Type: image/jpeg\r\n\r\n' + frame_bytes + b'\r\n')
        else:
            # Kirim frame kosong jika tidak ada frame
            yield (b'--frame\r\n'
                   b'Content-Type: image/jpeg\r\n\r\n' + b'\r\n')
        
        time.sleep(0.033)  # ~30 FPS

@app.route('/')
def index():
    """Halaman utama"""
    return render_template('index.html')

@app.route('/video_feed')
def video_feed():
    """Endpoint untuk streaming video"""
    return Response(generate_frames(),
                   mimetype='multipart/x-mixed-replace; boundary=frame')

@app.route('/ptz', methods=['POST'])
def control_ptz():
    """
    Endpoint untuk kontrol PTZ
    
    Expected JSON payload:
    {
        "direction": "up|down|left|right|zoom_in|zoom_out|stop",
        "duration": 1.0  // optional, default 1.0 second
    }
    """
    global ptz_controller
    
    try:
        data = request.get_json()
        
        if not data or 'direction' not in data:
            return jsonify({
                'success': False,
                'message': 'Parameter direction diperlukan'
            }), 400
        
        direction = data['direction']
        duration = data.get('duration', 1.0)
        
        # Validasi direction
        valid_directions = ['up', 'down', 'left', 'right', 'zoom_in', 'zoom_out', 'stop']
        if direction not in valid_directions:
            return jsonify({
                'success': False,
                'message': f'Direction tidak valid. Gunakan: {", ".join(valid_directions)}'
            }), 400
        
        # Validasi duration
        if not isinstance(duration, (int, float)) or duration < 0 or duration > 10:
            return jsonify({
                'success': False,
                'message': 'Duration harus berupa angka antara 0-10 detik'
            }), 400
        
        if ptz_controller is None:
            return jsonify({
                'success': False,
                'message': 'PTZ controller tidak tersedia'
            }), 503
        
        # Eksekusi perintah PTZ
        success = ptz_controller.move_ptz(direction, duration)
        
        if success:
            logger.info(f"🎯 PTZ command executed: {direction} for {duration}s")
            return jsonify({
                'success': True,
                'message': f'PTZ bergerak {direction} selama {duration} detik',
                'direction': direction,
                'duration': duration
            })
        else:
            return jsonify({
                'success': False,
                'message': 'Gagal mengeksekusi perintah PTZ'
            }), 500
            
    except Exception as e:
        logger.error(f"❌ Error dalam kontrol PTZ: {e}")
        return jsonify({
            'success': False,
            'message': f'Error server: {str(e)}'
        }), 500

@app.route('/ptz/status', methods=['GET'])
def get_ptz_status():
    """Endpoint untuk mendapatkan status PTZ"""
    global ptz_controller
    
    try:
        if ptz_controller is None:
            return jsonify({
                'success': False,
                'message': 'PTZ controller tidak tersedia'
            }), 503
        
        status = ptz_controller.get_ptz_status()
        
        return jsonify({
            'success': True,
            'status': status,
            'connected': ptz_controller.is_connected()
        })
        
    except Exception as e:
        logger.error(f"❌ Error mendapatkan status PTZ: {e}")
        return jsonify({
            'success': False,
            'message': f'Error server: {str(e)}'
        }), 500

@app.route('/ptz/presets', methods=['GET'])
def get_ptz_presets():
    """Endpoint untuk mendapatkan daftar preset PTZ"""
    global ptz_controller
    
    try:
        if ptz_controller is None:
            return jsonify({
                'success': False,
                'message': 'PTZ controller tidak tersedia'
            }), 503
        
        presets = ptz_controller.get_presets()
        
        return jsonify({
            'success': True,
            'presets': presets
        })
        
    except Exception as e:
        logger.error(f"❌ Error mendapatkan preset PTZ: {e}")
        return jsonify({
            'success': False,
            'message': f'Error server: {str(e)}'
        }), 500

@app.route('/ptz/preset/<preset_token>', methods=['POST'])
def goto_ptz_preset(preset_token):
    """Endpoint untuk pindah ke preset tertentu"""
    global ptz_controller
    
    try:
        if ptz_controller is None:
            return jsonify({
                'success': False,
                'message': 'PTZ controller tidak tersedia'
            }), 503
        
        success = ptz_controller.move_to_preset(preset_token)
        
        if success:
            return jsonify({
                'success': True,
                'message': f'Pindah ke preset {preset_token}',
                'preset_token': preset_token
            })
        else:
            return jsonify({
                'success': False,
                'message': 'Gagal pindah ke preset'
            }), 500
            
    except Exception as e:
        logger.error(f"❌ Error pindah ke preset: {e}")
        return jsonify({
            'success': False,
            'message': f'Error server: {str(e)}'
        }), 500

@app.route('/camera/detection_stats', methods=['GET'])
def get_detection_stats():
    """Endpoint untuk mendapatkan statistik deteksi"""
    global camera_stream
    
    try:
        if camera_stream is None:
            return jsonify({
                'success': False,
                'message': 'Camera stream tidak tersedia'
            }), 503
        
        stats = camera_stream.get_detection_stats()
        
        return jsonify({
            'success': True,
            'stats': stats
        })
        
    except Exception as e:
        logger.error(f"❌ Error mendapatkan detection stats: {e}")
        return jsonify({
            'success': False,
            'message': f'Error server: {str(e)}'
        }), 500

@app.route('/camera/set_confidence', methods=['POST'])
def set_confidence_threshold():
    """Endpoint untuk mengatur confidence threshold"""
    global camera_stream
    
    try:
        data = request.get_json()
        
        if not data or 'threshold' not in data:
            return jsonify({
                'success': False,
                'message': 'Parameter threshold diperlukan'
            }), 400
        
        threshold = data['threshold']
        
        if not isinstance(threshold, (int, float)) or threshold < 0.1 or threshold > 1.0:
            return jsonify({
                'success': False,
                'message': 'Threshold harus berupa angka antara 0.1-1.0'
            }), 400
        
        if camera_stream is None:
            return jsonify({
                'success': False,
                'message': 'Camera stream tidak tersedia'
            }), 503
        
        camera_stream.set_confidence_threshold(threshold)
        
        return jsonify({
            'success': True,
            'message': f'Confidence threshold set to {threshold}',
            'threshold': threshold
        })
        
    except Exception as e:
        logger.error(f"❌ Error setting confidence threshold: {e}")
        return jsonify({
            'success': False,
            'message': f'Error server: {str(e)}'
        }), 500

@app.route('/camera/toggle_detection', methods=['POST'])
def toggle_detection():
    """Endpoint untuk toggle object detection"""
    global camera_stream
    
    try:
        if camera_stream is None:
            return jsonify({
                'success': False,
                'message': 'Camera stream tidak tersedia'
            }), 503
        
        camera_stream.toggle_detection()
        
        return jsonify({
            'success': True,
            'message': 'Object detection toggled',
            'detection_enabled': camera_stream.detection_enabled
        })
        
    except Exception as e:
        logger.error(f"❌ Error toggle detection: {e}")
        return jsonify({
            'success': False,
            'message': f'Error server: {str(e)}'
        }), 500



@app.route('/api/chat', methods=['POST'])
def chat_with_gemini():
    """Endpoint untuk chat dengan Gemini API"""
    try:
        data = request.get_json()
        
        if not data or 'message' not in data:
            return jsonify({
                'success': False,
                'message': 'Parameter message diperlukan'
            }), 400
        
        user_message = data['message']
        sensor_data = data.get('sensor_data', {})
        
        # Buat konteks sensor
        sensor_context = create_sensor_context(sensor_data)
        
        # Bangun prompt
        prompt = f"""
Anda adalah asisten IoTernak yang membantu monitoring peternakan ayam.

Data sensor saat ini:
{sensor_context}

Anda bisa:
1. Memberikan informasi tentang kondisi sensor
2. Memberikan saran berdasarkan data sensor
3. Mengontrol kamera PTZ (dengan memberikan instruksi yang akan dieksekusi)

Pesan user: "{user_message}"

Berikan respons yang informatif dan membantu dalam bahasa Indonesia. Jika user meminta kontrol PTZ, berikan konfirmasi bahwa perintah akan dieksekusi.
""".strip()

        # Panggil Gemini
        response_text = call_gemini_api(prompt)

        return jsonify({
            'success': True,
            'response': response_text,
            'sensor_context': sensor_context
        })
        
    except Exception as e:
        logger.exception("❌ Terjadi error di endpoint /api/chat")
        return jsonify({
            'success': False,
            'message': f'Error server: {str(e)}'
        }), 500

def create_sensor_context(sensor_data):
    """Buat konteks dari data sensor"""
    if not sensor_data:
        return "Data sensor tidak tersedia"
    
    context_parts = []
    
    if 'temperature' in sensor_data:
        val = sensor_data['temperature']
        context_parts.append(f"- Suhu: {val}°C (Status: {get_temperature_status(val)})")
    
    if 'humidity' in sensor_data:
        val = sensor_data['humidity']
        context_parts.append(f"- Kelembaban: {val}% (Status: {get_humidity_status(val)})")
    
    if 'ldr' in sensor_data:
        val = sensor_data['ldr']
        context_parts.append(f"- Cahaya (LDR): {val} (Status: {get_ldr_status(val)})")
    
    if 'gas' in sensor_data:
        val = sensor_data['gas']
        context_parts.append(f"- Gas: {val} (Status: {get_gas_status(val)})")
    
    if 'gasDetected' in sensor_data:
        val = sensor_data['gasDetected']
        context_parts.append(f"- Gas Terdeteksi: {'Ya' if val else 'Tidak'} (Status: {'danger' if val else 'normal'})")

    return '\n'.join(context_parts)

def get_temperature_status(value):
    if value < 20 or value > 35:
        return 'danger'
    elif value < 22 or value > 32:
        return 'warning'
    return 'normal'

def get_humidity_status(value):
    if value < 30 or value > 80:
        return 'danger'
    elif value < 40 or value > 70:
        return 'warning'
    return 'normal'

def get_ldr_status(value):
    if value < 100 or value > 800:
        return 'danger'
    elif value < 200 or value > 600:
        return 'warning'
    return 'normal'

def get_gas_status(value):
    if value > 500:
        return 'danger'
    elif value > 300:
        return 'warning'
    return 'normal'

def call_gemini_api(prompt):
    """Panggil Gemini API dengan pengecekan error"""
    try:
        request_body = {
            "contents": [{
                "parts": [{"text": prompt}]
            }],
            "generationConfig": {
                "temperature": 0.7,
                "topK": 40,
                "topP": 0.95,
                "maxOutputTokens": 1024,
            }
        }

        response = requests.post(
            GEMINI_API_URL,
            headers={"Content-Type": "application/json"},
            json=request_body,
            timeout=30
        )

        if response.status_code == 200:
            data = response.json()

            # Tambahkan pengecekan aman
            if (
                "candidates" in data and
                len(data["candidates"]) > 0 and
                "content" in data["candidates"][0] and
                "parts" in data["candidates"][0]["content"] and
                len(data["candidates"][0]["content"]["parts"]) > 0
            ):
                return data["candidates"][0]["content"]["parts"][0]["text"]

            logger.error("Respons Gemini tidak lengkap.")
            return "Maaf, tidak bisa mendapatkan jawaban dari AI."
        else:
            logger.error(f"Gemini API error: {response.status_code} - {response.text}")
            return "Maaf, terjadi kesalahan dari server AI."

    except requests.exceptions.Timeout:
        logger.error("Timeout saat menghubungi Gemini API")
        return "Maaf, waktu koneksi habis. Silakan coba lagi."

    except Exception as e:
        logger.error(f"Error panggil Gemini: {e}")
        return "Maaf, terjadi gangguan teknis."


            
    except requests.exceptions.Timeout:
        logger.error("Gemini API timeout")
        return "Maaf, permintaan timeout. Silakan coba lagi."
    except Exception as e:
        logger.error(f"Error calling Gemini API: {e}")
        return "Maaf, terjadi kesalahan dalam memproses permintaan Anda."

@app.route('/system/status', methods=['GET'])
def get_system_status():
    """Endpoint untuk mendapatkan status sistem"""
    global system_status, camera_stream, ptz_controller
    
    # Update status terkini
    if camera_stream:
        system_status['camera_connected'] = camera_stream.is_connected()
        system_status['streaming'] = camera_stream.running
    
    if ptz_controller:
        system_status['ptz_connected'] = ptz_controller.is_connected()
    
    system_status['last_update'] = time.time()
    
    return jsonify({
        'success': True,
        'status': system_status,
        'uptime': time.time() - app.start_time if hasattr(app, 'start_time') else 0
    })

@app.route('/system/restart', methods=['POST'])
def restart_system():
    """Endpoint untuk restart sistem"""
    try:
        # Stop existing services
        if camera_stream:
            camera_stream.stop_stream()
        
        if ptz_controller:
            ptz_controller.disconnect()
        
        # Reinitialize
        initialize_system()
        
        return jsonify({
            'success': True,
            'message': 'Sistem berhasil direstart'
        })
        
    except Exception as e:
        logger.error(f"❌ Error restart sistem: {e}")
        return jsonify({
            'success': False,
            'message': f'Error restart: {str(e)}'
        }), 500

@app.errorhandler(404)
def not_found(error):
    """Handler untuk 404 error"""
    return jsonify({
        'success': False,
        'message': 'Endpoint tidak ditemukan'
    }), 404

@app.errorhandler(500)
def internal_error(error):
    """Handler untuk 500 error"""
    return jsonify({
        'success': False,
        'message': 'Internal server error'
    }), 500

def cleanup_system():
    """Cleanup sistem saat aplikasi ditutup"""
    global camera_stream, ptz_controller
    
    logger.info("🧹 Membersihkan sistem...")
    
    if camera_stream:
        camera_stream.stop_stream()
    
    if ptz_controller:
        ptz_controller.disconnect()
    
    logger.info("✅ Sistem dibersihkan")

if __name__ == '__main__':
    try:
        # Set start time
        app.start_time = time.time()
        
        # Initialize system
        initialize_system()
        
        # Start Flask app
        logger.info("🌐 Memulai Flask server...")
        logger.info("📱 Akses web interface di: http://0.0.0.0:5000")
        logger.info("📹 Video stream di: http://0.0.0.0:5000/video_feed")
        logger.info("🎮 PTZ control API di: http://0.0.0.0:5000/ptz")
        
        app.run(
            host='0.0.0.0',  # Listen pada semua interface
            port=5000,
            debug=False,     # Set False untuk production
            threaded=True    # Enable threading untuk multiple requests
        )
        
    except KeyboardInterrupt:
        logger.info("🛑 Server dihentikan oleh user")
    except Exception as e:
        logger.error(f"❌ Error menjalankan server: {e}")
    finally:
        cleanup_system()