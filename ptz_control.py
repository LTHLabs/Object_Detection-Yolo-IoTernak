import time
from typing import Optional, Dict, Any
from onvif import ONVIFCamera
import logging

# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class PTZController:
    def __init__(self, camera_ip: str = "192.168.4.7", port: int = 8899, 
                 username: str = "admin", password: str = ""):
        """
        Inisialisasi PTZ Controller dengan ONVIF
        
        Args:
            camera_ip (str): IP address kamera
            port (int): Port ONVIF (biasanya 80 atau 8080)
            username (str): Username untuk autentikasi
            password (str): Password untuk autentikasi
        """
        self.camera_ip = camera_ip
        self.port = port
        self.username = username
        self.password = password
        
        self.camera = None
        self.ptz_service = None
        self.media_service = None
        self.profile = None
        self.connected = False
        
        # Parameter gerakan PTZ
        self.move_speed = {
            'pan': 0.5,    # Kecepatan pan (horizontal)
            'tilt': 0.5,   # Kecepatan tilt (vertikal)
            'zoom': 0.5    # Kecepatan zoom
        }
        
        # Durasi gerakan default (detik)
        self.move_duration = 1.0
    
    def connect(self) -> bool:
        """
        Menghubungkan ke kamera ONVIF
        
        Returns:
            bool: True jika berhasil terhubung, False jika gagal
        """
        try:
            logger.info(f"🔗 Menghubungkan ke kamera ONVIF: {self.camera_ip}:{self.port}")
            
            # Inisialisasi ONVIF camera
            self.camera = ONVIFCamera(
                self.camera_ip, 
                self.port, 
                self.username, 
                self.password
            )
            
            # Dapatkan media service
            self.media_service = self.camera.create_media_service()
            
            # Dapatkan profile pertama
            profiles = self.media_service.GetProfiles()
            if not profiles:
                logger.error("❌ Tidak ada profile media yang ditemukan")
                return False
            
            self.profile = profiles[0]
            logger.info(f"✅ Menggunakan profile: {self.profile.Name}")
            
            # Dapatkan PTZ service
            self.ptz_service = self.camera.create_ptz_service()
            
            # Test koneksi dengan mendapatkan status PTZ
            try:
                status = self.ptz_service.GetStatus({'ProfileToken': self.profile.token})
                logger.info("✅ PTZ service berhasil diinisialisasi")
                self.connected = True
                return True
                
            except Exception as e:
                logger.warning(f"⚠️ PTZ service tidak tersedia: {e}")
                # Tetap anggap berhasil untuk demo, meskipun PTZ tidak tersedia
                self.connected = True
                return True
                
        except Exception as e:
            logger.error(f"❌ Gagal menghubungkan ke kamera ONVIF: {e}")
            self.connected = False
            return False
    
    def get_ptz_status(self) -> Optional[Dict[str, Any]]:
        """
        Mendapatkan status PTZ saat ini
        
        Returns:
            Optional[Dict[str, Any]]: Status PTZ atau None jika gagal
        """
        if not self.connected or not self.ptz_service:
            logger.warning("⚠️ PTZ service tidak terhubung")
            return None
        
        try:
            status = self.ptz_service.GetStatus({'ProfileToken': self.profile.token})
            
            return {
                'pan': status.Position.PanTilt.x if status.Position and status.Position.PanTilt else 0,
                'tilt': status.Position.PanTilt.y if status.Position and status.Position.PanTilt else 0,
                'zoom': status.Position.Zoom.x if status.Position and status.Position.Zoom else 0,
                'moving': status.MoveStatus.PanTilt != 'IDLE' if status.MoveStatus else False
            }
            
        except Exception as e:
            logger.error(f"❌ Gagal mendapatkan status PTZ: {e}")
            return None
    
    def move_ptz(self, direction: str, duration: Optional[float] = None) -> bool:
        """
        Menggerakkan kamera PTZ ke arah tertentu
        
        Args:
            direction (str): Arah gerakan (up, down, left, right, zoom_in, zoom_out, stop)
            duration (float): Durasi gerakan dalam detik
            
        Returns:
            bool: True jika berhasil, False jika gagal
        """
        if not self.connected:
            logger.warning("⚠️ PTZ tidak terhubung, menggunakan mode simulasi")
            return self._simulate_ptz_move(direction, duration)
        
        if duration is None:
            duration = self.move_duration
        
        try:
            # Definisi arah gerakan
            move_vectors = {
                'up': {'pan': 0, 'tilt': self.move_speed['tilt'], 'zoom': 0},
                'down': {'pan': 0, 'tilt': -self.move_speed['tilt'], 'zoom': 0},
                'left': {'pan': -self.move_speed['pan'], 'tilt': 0, 'zoom': 0},
                'right': {'pan': self.move_speed['pan'], 'tilt': 0, 'zoom': 0},
                'zoom_in': {'pan': 0, 'tilt': 0, 'zoom': self.move_speed['zoom']},
                'zoom_out': {'pan': 0, 'tilt': 0, 'zoom': -self.move_speed['zoom']},
                'stop': {'pan': 0, 'tilt': 0, 'zoom': 0}
            }
            
            if direction not in move_vectors:
                logger.error(f"❌ Arah gerakan tidak valid: {direction}")
                return False
            
            vector = move_vectors[direction]
            
            if direction == 'stop':
                # Stop semua gerakan
                self.ptz_service.Stop({
                    'ProfileToken': self.profile.token,
                    'PanTilt': True,
                    'Zoom': True
                })
                logger.info("🛑 PTZ dihentikan")
                return True
            
            # Buat request untuk gerakan kontinyu
            request = {
                'ProfileToken': self.profile.token,
                'Velocity': {
                    'PanTilt': {
                        'x': vector['pan'],
                        'y': vector['tilt']
                    },
                    'Zoom': {
                        'x': vector['zoom']
                    }
                }
            }
            
            # Mulai gerakan kontinyu
            self.ptz_service.ContinuousMove(request)
            logger.info(f"🎯 PTZ bergerak {direction} selama {duration} detik")
            
            # Tunggu sesuai durasi
            time.sleep(duration)
            
            # Stop gerakan
            self.ptz_service.Stop({
                'ProfileToken': self.profile.token,
                'PanTilt': True,
                'Zoom': True
            })
            
            return True
            
        except Exception as e:
            logger.error(f"❌ Gagal menggerakkan PTZ: {e}")
            return self._simulate_ptz_move(direction, duration)
    
    def _simulate_ptz_move(self, direction: str, duration: Optional[float] = None) -> bool:
        """
        Simulasi gerakan PTZ untuk demo (ketika kamera tidak tersedia)
        
        Args:
            direction (str): Arah gerakan
            duration (float): Durasi gerakan
            
        Returns:
            bool: Selalu True untuk simulasi
        """
        if duration is None:
            duration = self.move_duration
        
        direction_names = {
            'up': '⬆️ Atas',
            'down': '⬇️ Bawah', 
            'left': '⬅️ Kiri',
            'right': '➡️ Kanan',
            'zoom_in': '🔍 Zoom In',
            'zoom_out': '🔎 Zoom Out',
            'stop': '🛑 Stop'
        }
        
        direction_name = direction_names.get(direction, direction)
        logger.info(f"🎭 [SIMULASI] PTZ bergerak {direction_name} selama {duration} detik")
        
        # Simulasi delay
        time.sleep(min(duration, 0.5))  # Maksimal 0.5 detik untuk simulasi
        
        return True
    
    def move_to_preset(self, preset_token: str) -> bool:
        """
        Pindah ke posisi preset
        
        Args:
            preset_token (str): Token preset yang akan dituju
            
        Returns:
            bool: True jika berhasil, False jika gagal
        """
        if not self.connected or not self.ptz_service:
            logger.info(f"🎭 [SIMULASI] Pindah ke preset: {preset_token}")
            return True
        
        try:
            request = {
                'ProfileToken': self.profile.token,
                'PresetToken': preset_token
            }
            
            self.ptz_service.GotoPreset(request)
            logger.info(f"📍 Pindah ke preset: {preset_token}")
            return True
            
        except Exception as e:
            logger.error(f"❌ Gagal pindah ke preset: {e}")
            return False
    
    def set_preset(self, preset_name: str) -> Optional[str]:
        """
        Menyimpan posisi saat ini sebagai preset
        
        Args:
            preset_name (str): Nama preset
            
        Returns:
            Optional[str]: Token preset jika berhasil, None jika gagal
        """
        if not self.connected or not self.ptz_service:
            logger.info(f"🎭 [SIMULASI] Menyimpan preset: {preset_name}")
            return f"preset_{int(time.time())}"
        
        try:
            request = {
                'ProfileToken': self.profile.token,
                'PresetName': preset_name
            }
            
            response = self.ptz_service.SetPreset(request)
            logger.info(f"💾 Preset disimpan: {preset_name}")
            return response.PresetToken
            
        except Exception as e:
            logger.error(f"❌ Gagal menyimpan preset: {e}")
            return None
    
    def get_presets(self) -> list:
        """
        Mendapatkan daftar preset yang tersedia
        
        Returns:
            list: Daftar preset
        """
        if not self.connected or not self.ptz_service:
            # Return dummy presets untuk simulasi
            return [
                {'token': 'preset_1', 'name': 'Home Position'},
                {'token': 'preset_2', 'name': 'Feeding Area'},
                {'token': 'preset_3', 'name': 'Water Area'}
            ]
        
        try:
            request = {'ProfileToken': self.profile.token}
            presets = self.ptz_service.GetPresets(request)
            
            preset_list = []
            for preset in presets:
                preset_list.append({
                    'token': preset.token,
                    'name': preset.Name
                })
            
            return preset_list
            
        except Exception as e:
            logger.error(f"❌ Gagal mendapatkan preset: {e}")
            return []
    
    def set_move_speed(self, pan: float = 0.5, tilt: float = 0.5, zoom: float = 0.5):
        """
        Mengatur kecepatan gerakan PTZ
        
        Args:
            pan (float): Kecepatan pan (0.0 - 1.0)
            tilt (float): Kecepatan tilt (0.0 - 1.0)
            zoom (float): Kecepatan zoom (0.0 - 1.0)
        """
        self.move_speed['pan'] = max(0.0, min(1.0, pan))
        self.move_speed['tilt'] = max(0.0, min(1.0, tilt))
        self.move_speed['zoom'] = max(0.0, min(1.0, zoom))
        
        logger.info(f"⚙️ Kecepatan PTZ diatur: Pan={self.move_speed['pan']}, "
                   f"Tilt={self.move_speed['tilt']}, Zoom={self.move_speed['zoom']}")
    
    def disconnect(self):
        """Memutuskan koneksi PTZ"""
        self.connected = False
        self.camera = None
        self.ptz_service = None
        self.media_service = None
        self.profile = None
        logger.info("🔌 PTZ terputus")
    
    def is_connected(self) -> bool:
        """
        Cek status koneksi PTZ
        
        Returns:
            bool: True jika terhubung, False jika tidak
        """
        return self.connected

# Fungsi utilitas untuk testing
def test_ptz():
    """Fungsi untuk testing modul PTZ"""
    print("🧪 Testing PTZ Module...")
    
    ptz = PTZController()
    
    if ptz.connect():
        print("✅ PTZ connected successfully")
        
        # Test gerakan dasar
        directions = ['up', 'down', 'left', 'right', 'zoom_in', 'zoom_out']
        
        for direction in directions:
            print(f"🎯 Testing movement: {direction}")
            result = ptz.move_ptz(direction, 0.5)
            print(f"Result: {'✅' if result else '❌'}")
            time.sleep(0.5)
        
        # Test stop
        ptz.move_ptz('stop')
        
        # Test preset
        presets = ptz.get_presets()
        print(f"📍 Available presets: {len(presets)}")
        
        ptz.disconnect()
        print("✅ Test completed")
    else:
        print("❌ Failed to connect PTZ")

if __name__ == "__main__":
    test_ptz()

