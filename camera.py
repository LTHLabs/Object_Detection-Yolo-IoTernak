import cv2
import numpy as np
import threading
import time
from typing import Optional, Tuple

class CameraStream:
    def __init__(self, rtsp_url: str = "rtsp://192.168.4.7/live/ch00_0"):
        """
        Inisialisasi stream kamera IP dengan RTSP
        
        Args:
            rtsp_url (str): URL RTSP kamera IP
        """
        self.rtsp_url = rtsp_url
        self.cap = None
        self.frame = None
        self.running = False
        self.thread = None
        self.lock = threading.Lock()
        
        # Parameter untuk dummy object detection
        self.detection_enabled = True
        self.dummy_detections = [
            {"x": 100, "y": 100, "w": 150, "h": 100, "label": "Ayam", "confidence": 0.85},
            {"x": 300, "y": 200, "w": 120, "h": 80, "label": "Ayam", "confidence": 0.92},
            {"x": 500, "y": 150, "w": 140, "h": 90, "label": "Ayam", "confidence": 0.78}
        ]
    
    def connect(self) -> bool:
        """
        Menghubungkan ke kamera IP
        
        Returns:
            bool: True jika berhasil terhubung, False jika gagal
        """
        try:
            self.cap = cv2.VideoCapture(self.rtsp_url)
            
            # Set buffer size untuk mengurangi latency
            self.cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
            
            # Set resolusi (opsional)
            self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
            self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
            
            if self.cap.isOpened():
                print(f"✅ Berhasil terhubung ke kamera: {self.rtsp_url}")
                return True
            else:
                print(f"❌ Gagal terhubung ke kamera: {self.rtsp_url}")
                return False
                
        except Exception as e:
            print(f"❌ Error saat menghubungkan kamera: {e}")
            return False
    
    def start_stream(self):
        """Memulai streaming video dalam thread terpisah"""
        if not self.connect():
            # Jika gagal terhubung ke RTSP, gunakan webcam default sebagai fallback
            print("🔄 Mencoba menggunakan webcam default sebagai fallback...")
            self.cap = cv2.VideoCapture(0)
            if not self.cap.isOpened():
                print("❌ Tidak dapat mengakses kamera manapun")
                return False
        
        self.running = True
        self.thread = threading.Thread(target=self._update_frame)
        self.thread.daemon = True
        self.thread.start()
        print("🎥 Streaming dimulai")
        return True
    
    def _update_frame(self):
        """Update frame secara kontinyu dalam thread terpisah"""
        while self.running:
            try:
                ret, frame = self.cap.read()
                if ret:
                    # Proses object detection
                    processed_frame = self._process_object_detection(frame)
                    
                    with self.lock:
                        self.frame = processed_frame.copy()
                else:
                    print("⚠️ Gagal membaca frame dari kamera")
                    time.sleep(0.1)
                    
            except Exception as e:
                print(f"❌ Error saat membaca frame: {e}")
                time.sleep(0.1)
    
    def _process_object_detection(self, frame: np.ndarray) -> np.ndarray:
        """
        Proses object detection dummy pada frame
        
        Args:
            frame (np.ndarray): Frame input dari kamera
            
        Returns:
            np.ndarray: Frame dengan bounding box dan label
        """
        if not self.detection_enabled:
            return frame
        
        processed_frame = frame.copy()
        height, width = frame.shape[:2]
        
        # Tambahkan dummy detections dengan posisi yang bervariasi
        for i, detection in enumerate(self.dummy_detections):
            # Variasi posisi berdasarkan waktu untuk simulasi gerakan
            time_offset = int(time.time() * 2) % 50
            x = (detection["x"] + time_offset * (i + 1)) % (width - detection["w"])
            y = (detection["y"] + time_offset * (i + 1) // 2) % (height - detection["h"])
            w = detection["w"]
            h = detection["h"]
            
            # Pastikan bounding box tidak keluar dari frame
            x = max(0, min(x, width - w))
            y = max(0, min(y, height - h))
            
            # Gambar bounding box
            cv2.rectangle(processed_frame, (x, y), (x + w, y + h), (0, 255, 0), 2)
            
            # Gambar label dan confidence
            label = f"{detection['label']} {detection['confidence']:.2f}"
            label_size = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.6, 2)[0]
            
            # Background untuk label
            cv2.rectangle(processed_frame, 
                         (x, y - label_size[1] - 10), 
                         (x + label_size[0], y), 
                         (0, 255, 0), -1)
            
            # Text label
            cv2.putText(processed_frame, label, 
                       (x, y - 5), 
                       cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 0), 2)
        
        # Tambahkan timestamp
        timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
        cv2.putText(processed_frame, timestamp, 
                   (10, height - 20), 
                   cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)
        
        # Tambahkan status info
        status_text = f"Deteksi: {len(self.dummy_detections)} ayam"
        cv2.putText(processed_frame, status_text, 
                   (10, 30), 
                   cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 255), 2)
        
        return processed_frame
    
    def get_frame(self) -> Optional[np.ndarray]:
        """
        Mendapatkan frame terbaru
        
        Returns:
            Optional[np.ndarray]: Frame terbaru atau None jika tidak ada
        """
        with self.lock:
            if self.frame is not None:
                return self.frame.copy()
            return None
    
    def get_jpeg_frame(self) -> Optional[bytes]:
        """
        Mendapatkan frame dalam format JPEG untuk streaming web
        
        Returns:
            Optional[bytes]: Frame dalam format JPEG atau None jika tidak ada
        """
        frame = self.get_frame()
        if frame is not None:
            # Encode frame ke JPEG
            ret, jpeg = cv2.imencode('.jpg', frame, [cv2.IMWRITE_JPEG_QUALITY, 80])
            if ret:
                return jpeg.tobytes()
        return None
    
    def toggle_detection(self):
        """Toggle object detection on/off"""
        self.detection_enabled = not self.detection_enabled
        status = "ON" if self.detection_enabled else "OFF"
        print(f"🔍 Object Detection: {status}")
    
    def stop_stream(self):
        """Menghentikan streaming video"""
        self.running = False
        if self.thread:
            self.thread.join()
        if self.cap:
            self.cap.release()
        print("🛑 Streaming dihentikan")
    
    def is_connected(self) -> bool:
        """
        Cek apakah kamera masih terhubung
        
        Returns:
            bool: True jika terhubung, False jika tidak
        """
        return self.cap is not None and self.cap.isOpened()

# Fungsi utilitas untuk testing
def test_camera():
    """Fungsi untuk testing modul kamera"""
    print("🧪 Testing Camera Module...")
    
    camera = CameraStream()
    
    if camera.start_stream():
        print("✅ Camera stream started successfully")
        
        # Test selama 10 detik
        for i in range(100):
            frame = camera.get_frame()
            if frame is not None:
                print(f"📸 Frame {i+1}: {frame.shape}")
                time.sleep(0.1)
            else:
                print(f"❌ No frame received at iteration {i+1}")
        
        camera.stop_stream()
        print("✅ Test completed")
    else:
        print("❌ Failed to start camera stream")

if __name__ == "__main__":
    test_camera()
