import cv2
import numpy as np
import threading
import time
from typing import Optional, Tuple, List, Dict
from ultralytics import YOLO
import os

class YOLOCameraStream:
    def __init__(self, rtsp_url: str = "rtsp://192.168.4.7/live/ch00_0", model_path: str = "yolov5n.pt"):
        """
        Inisialisasi stream kamera IP dengan RTSP dan YOLOv5s
        
        Args:
            rtsp_url (str): URL RTSP kamera IP
            model_path (str): Path ke model YOLOv5s
        """
        self.rtsp_url = rtsp_url
        self.model_path = model_path
        self.cap = None
        self.frame = None
        self.running = False
        self.thread = None
        self.lock = threading.Lock()
        
        # Inisialisasi model YOLO
        self.model = None
        self.detection_enabled = True
        self.confidence_threshold = 0.5
        self.nms_threshold = 0.4
        
        # Statistik deteksi
        self.detection_stats = {
            'total_objects': 0,
            'person_count': 0,
            'last_detection_time': None,
            'fps': 0
        }
        
        # COCO class names (YOLOv5 menggunakan COCO dataset)
        self.class_names = [
            'person', 'bicycle', 'car', 'motorcycle', 'airplane', 'bus', 'train', 'truck', 'boat',
            'traffic light', 'fire hydrant', 'stop sign', 'parking meter', 'bench', 'bird', 'cat',
            'dog', 'horse', 'sheep', 'cow', 'elephant', 'bear', 'zebra', 'giraffe', 'backpack',
            'umbrella', 'handbag', 'tie', 'suitcase', 'frisbee', 'skis', 'snowboard', 'sports ball',
            'kite', 'baseball bat', 'baseball glove', 'skateboard', 'surfboard', 'tennis racket',
            'bottle', 'wine glass', 'cup', 'fork', 'knife', 'spoon', 'bowl', 'banana', 'apple',
            'sandwich', 'orange', 'broccoli', 'carrot', 'hot dog', 'pizza', 'donut', 'cake',
            'chair', 'couch', 'potted plant', 'bed', 'dining table', 'toilet', 'tv', 'laptop',
            'mouse', 'remote', 'keyboard', 'cell phone', 'microwave', 'oven', 'toaster', 'sink',
            'refrigerator', 'book', 'clock', 'vase', 'scissors', 'teddy bear', 'hair drier',
            'toothbrush'
        ]
        
        # Warna untuk bounding box (BGR format)
        self.colors = [
            (255, 0, 0),    # Merah untuk person
            (0, 255, 0),    # Hijau untuk objek lain
            (0, 0, 255),    # Biru
            (255, 255, 0),  # Cyan
            (255, 0, 255),  # Magenta
            (0, 255, 255),  # Kuning
        ]
        
        self._load_model()
    
    def _load_model(self):
        """Load model YOLOv5s"""
        try:
            model_full_path = os.path.join(os.getcwd(), self.model_path)
            if os.path.exists(model_full_path):
                print(f"🤖 Loading YOLOv5s model from: {model_full_path}")
                self.model = YOLO(model_full_path)
                print("✅ YOLOv5s model loaded successfully")
            else:
                print(f"⚠️ Model file not found: {model_full_path}")
                print("🔄 Downloading YOLOv5s model...")
                self.model = YOLO('yolov5s.pt')  # Akan download otomatis
                print("✅ YOLOv5s model downloaded and loaded")
                
        except Exception as e:
            print(f"❌ Error loading YOLOv5s model: {e}")
            print("🔄 Falling back to dummy detection...")
            self.model = None
    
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
        print("🎥 Streaming dengan YOLOv5s dimulai")
        return True
    
    def _update_frame(self):
        """Update frame secara kontinyu dalam thread terpisah"""
        fps_counter = 0
        fps_start_time = time.time()
        
        while self.running:
            try:
                ret, frame = self.cap.read()
                if ret:
                    # Proses object detection
                    processed_frame = self._process_yolo_detection(frame)
                    
                    with self.lock:
                        self.frame = processed_frame.copy()
                    
                    # Hitung FPS
                    fps_counter += 1
                    if fps_counter % 30 == 0:  # Update FPS setiap 30 frame
                        fps_end_time = time.time()
                        self.detection_stats['fps'] = 30 / (fps_end_time - fps_start_time)
                        fps_start_time = fps_end_time
                        
                else:
                    print("⚠️ Gagal membaca frame dari kamera")
                    time.sleep(0.1)
                    
            except Exception as e:
                print(f"❌ Error saat membaca frame: {e}")
                time.sleep(0.1)
    
    def _process_yolo_detection(self, frame: np.ndarray) -> np.ndarray:
        """
        Proses object detection menggunakan YOLOv5s
        
        Args:
            frame (np.ndarray): Frame input dari kamera
            
        Returns:
            np.ndarray: Frame dengan bounding box dan label
        """
        if not self.detection_enabled:
            return self._add_overlay_info(frame, [])
        
        if self.model is None:
            return self._process_dummy_detection(frame)
        
        try:
            # Jalankan inferensi YOLOv5s
            results = self.model(frame, conf=self.confidence_threshold, iou=self.nms_threshold)
            
            # Parse hasil deteksi
            detections = []
            for result in results:
                boxes = result.boxes
                if boxes is not None:
                    for box in boxes:
                        # Ekstrak informasi bounding box
                        x1, y1, x2, y2 = box.xyxy[0].cpu().numpy()
                        confidence = box.conf[0].cpu().numpy()
                        class_id = int(box.cls[0].cpu().numpy())
                        
                        if class_id < len(self.class_names):
                            class_name = self.class_names[class_id]
                            
                            detections.append({
                                'bbox': [int(x1), int(y1), int(x2), int(y2)],
                                'confidence': float(confidence),
                                'class_id': class_id,
                                'class_name': class_name
                            })
            
            # Update statistik
            self._update_detection_stats(detections)
            
            # Gambar bounding box dan label
            processed_frame = self._draw_detections(frame, detections)
            
            return processed_frame
            
        except Exception as e:
            print(f"❌ Error dalam YOLOv5s detection: {e}")
            return self._process_dummy_detection(frame)
    
    def _process_dummy_detection(self, frame: np.ndarray) -> np.ndarray:
        """Fallback ke dummy detection jika YOLOv5s gagal"""
        dummy_detections = [
            {
                'bbox': [100, 100, 250, 200],
                'confidence': 0.85,
                'class_id': 0,
                'class_name': 'person'
            }
        ]
        
        self._update_detection_stats(dummy_detections)
        return self._draw_detections(frame, dummy_detections)
    
    def _draw_detections(self, frame: np.ndarray, detections: List[Dict]) -> np.ndarray:
        """
        Gambar bounding box dan label pada frame
        
        Args:
            frame (np.ndarray): Frame input
            detections (List[Dict]): List deteksi objek
            
        Returns:
            np.ndarray: Frame dengan bounding box
        """
        processed_frame = frame.copy()
        
        for detection in detections:
            x1, y1, x2, y2 = detection['bbox']
            confidence = detection['confidence']
            class_name = detection['class_name']
            class_id = detection['class_id']
            
            # Pilih warna berdasarkan class
            color = self.colors[0] if class_name == 'person' else self.colors[1]
            
            # Gambar bounding box
            cv2.rectangle(processed_frame, (x1, y1), (x2, y2), color, 2)
            
            # Siapkan label
            label = f"{class_name} {confidence:.2f}"
            label_size = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.6, 2)[0]
            
            # Background untuk label
            cv2.rectangle(processed_frame, 
                         (x1, y1 - label_size[1] - 10), 
                         (x1 + label_size[0], y1), 
                         color, -1)
            
            # Text label
            cv2.putText(processed_frame, label, 
                       (x1, y1 - 5), 
                       cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
        
        # Tambahkan overlay info
        return self._add_overlay_info(processed_frame, detections)
    
    def _add_overlay_info(self, frame: np.ndarray, detections: List[Dict]) -> np.ndarray:
        """Tambahkan informasi overlay pada frame"""
        height, width = frame.shape[:2]
        
        # Timestamp
        timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
        cv2.putText(frame, timestamp, 
                   (10, height - 20), 
                   cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)
        
        # Status info
        person_count = sum(1 for d in detections if d['class_name'] == 'person')
        total_objects = len(detections)
        
        status_text = f"Objects: {total_objects} | Persons: {person_count}"
        cv2.putText(frame, status_text, 
                   (10, 30), 
                   cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 255), 2)
        
        # FPS info
        fps_text = f"FPS: {self.detection_stats['fps']:.1f}"
        cv2.putText(frame, fps_text, 
                   (10, 60), 
                   cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2)
        
        # Model info
        model_text = "YOLOv5s" if self.model else "Dummy"
        cv2.putText(frame, f"Model: {model_text}", 
                   (10, 90), 
                   cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 0, 255), 2)
        
        return frame
    
    def _update_detection_stats(self, detections: List[Dict]):
        """Update statistik deteksi"""
        self.detection_stats['total_objects'] = len(detections)
        self.detection_stats['person_count'] = sum(1 for d in detections if d['class_name'] == 'person')
        self.detection_stats['last_detection_time'] = time.time()
    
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
    
    def get_detection_stats(self) -> Dict:
        """
        Mendapatkan statistik deteksi terkini
        
        Returns:
            Dict: Statistik deteksi
        """
        return self.detection_stats.copy()
    
    def set_confidence_threshold(self, threshold: float):
        """Set confidence threshold untuk deteksi"""
        self.confidence_threshold = max(0.1, min(1.0, threshold))
        print(f"🎯 Confidence threshold set to: {self.confidence_threshold}")
    
    def set_nms_threshold(self, threshold: float):
        """Set NMS threshold untuk deteksi"""
        self.nms_threshold = max(0.1, min(1.0, threshold))
        print(f"🎯 NMS threshold set to: {self.nms_threshold}")
    
    def toggle_detection(self):
        """Toggle object detection on/off"""
        self.detection_enabled = not self.detection_enabled
        status = "ON" if self.detection_enabled else "OFF"
        print(f"🔍 YOLOv5s Detection: {status}")
    
    def stop_stream(self):
        """Menghentikan streaming video"""
        self.running = False
        if self.thread:
            self.thread.join()
        if self.cap:
            self.cap.release()
        print("🛑 YOLOv5s streaming dihentikan")
    
    def is_connected(self) -> bool:
        """
        Cek apakah kamera masih terhubung
        
        Returns:
            bool: True jika terhubung, False jika tidak
        """
        return self.cap is not None and self.cap.isOpened()

# Fungsi utilitas untuk testing
def test_yolo_camera():
    """Fungsi untuk testing modul kamera YOLOv5s"""
    print("🧪 Testing YOLOv5s Camera Module...")
    
    camera = YOLOCameraStream()
    
    if camera.start_stream():
        print("✅ YOLOv5s camera stream started successfully")
        
        # Test selama 10 detik
        for i in range(100):
            frame = camera.get_frame()
            if frame is not None:
                stats = camera.get_detection_stats()
                print(f"📸 Frame {i+1}: {frame.shape}, Objects: {stats['total_objects']}, Persons: {stats['person_count']}")
                time.sleep(0.1)
            else:
                print(f"❌ No frame received at iteration {i+1}")
        
        camera.stop_stream()
        print("✅ Test completed")
    else:
        print("❌ Failed to start YOLOv5s camera stream")

if __name__ == "__main__":
    test_yolo_camera()

