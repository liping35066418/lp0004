import os
import uuid
import wave
import struct
import json
from datetime import datetime
from typing import List, Dict, Optional, Tuple
import numpy as np
from .utils import logger, load_json, save_json, get_config, BASE_DIR


class RecordManager:
    def __init__(self):
        config = get_config()
        storage_cfg = config.get('storage', {})
        self.records_path = BASE_DIR / storage_cfg.get('records_file', 'data/records.json')
        self.audio_dir = BASE_DIR / storage_cfg.get('audio_dir', 'data/audio')
        self.audio_dir.mkdir(parents=True, exist_ok=True)
        self.records_data = load_json(str(self.records_path), {'records': []})
        self.records = self.records_data.get('records', [])

    def _save_records(self):
        self.records_data['records'] = self.records
        save_json(str(self.records_path), self.records_data)

    def add_record(self, record: Dict) -> str:
        record_id = str(uuid.uuid4())[:8]
        timestamp = datetime.now().isoformat()
        full_record = {
            'id': record_id,
            'timestamp': timestamp,
            'datetime_str': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            'original_text': record.get('original_text', ''),
            'edited_text': record.get('edited_text', ''),
            **record
        }
        self.records.insert(0, full_record)
        self._save_records()
        logger.info(f'新增记录: {record_id} 情绪={record.get("emotion")}')
        return record_id

    def get_records(self, limit: int = 100, emotion: Optional[str] = None,
                    start_date: Optional[str] = None, end_date: Optional[str] = None) -> List[Dict]:
        result = self.records
        if emotion:
            result = [r for r in result if r.get('emotion') == emotion]
        if start_date:
            result = [r for r in result if r.get('datetime_str', '') >= start_date]
        if end_date:
            result = [r for r in result if r.get('datetime_str', '') <= end_date + ' 23:59:59']
        return result[:limit]

    def get_record(self, record_id: str) -> Optional[Dict]:
        for r in self.records:
            if r.get('id') == record_id:
                return r
        return None

    def delete_record(self, record_id: str) -> bool:
        for i, r in enumerate(self.records):
            if r.get('id') == record_id:
                audio_file = r.get('audio_file')
                if audio_file:
                    audio_path = self.audio_dir / audio_file
                    if audio_path.exists():
                        try:
                            audio_path.unlink()
                        except Exception as e:
                            logger.warning(f'删除音频失败: {e}')
                removed = self.records.pop(i)
                self._save_records()
                logger.info(f'删除记录: {removed.get("id")}')
                return True
        return False

    def delete_all_records(self) -> int:
        count = len(self.records)
        for r in self.records:
            audio_file = r.get('audio_file')
            if audio_file:
                audio_path = self.audio_dir / audio_file
                if audio_path.exists():
                    try:
                        audio_path.unlink()
                    except Exception:
                        pass
        self.records = []
        self._save_records()
        logger.warning(f'清空所有记录: {count} 条')
        return count

    def get_statistics(self) -> Dict:
        total = len(self.records)
        emotion_count = {}
        for r in self.records:
            emo = r.get('emotion', 'unknown')
            emotion_count[emo] = emotion_count.get(emo, 0) + 1
        return {
            'total': total,
            'emotion_distribution': emotion_count,
            'last_record': self.records[0] if self.records else None
        }

    def save_audio(self, audio_bytes: bytes, sample_rate: int = 16000, channels: int = 1) -> str:
        audio_id = str(uuid.uuid4())[:12]
        filename = f'{audio_id}_{datetime.now().strftime("%Y%m%d_%H%M%S")}.wav'
        filepath = self.audio_dir / filename
        try:
            with wave.open(str(filepath), 'wb') as wf:
                wf.setnchannels(channels)
                wf.setsampwidth(2)
                wf.setframerate(sample_rate)
                wf.writeframes(audio_bytes)
            logger.info(f'音频已保存: {filename}')
            return filename
        except Exception as e:
            logger.error(f'保存音频失败: {e}')
            return ''

    def export_records(self, format_type: str = 'json', start_date: Optional[str] = None,
                       end_date: Optional[str] = None) -> Tuple[str, str, bytes]:
        records = self.records
        if start_date:
            records = [r for r in records if r.get('datetime_str', '') >= start_date]
        if end_date:
            records = [r for r in records if r.get('datetime_str', '') <= end_date + ' 23:59:59']

        date_suffix = ''
        if start_date or end_date:
            sd = start_date or 'all'
            ed = end_date or datetime.now().strftime('%Y%m%d')
            date_suffix = f'_{sd}_{ed}'

        if format_type == 'json':
            data = {'records': records}
            content = json.dumps(data, ensure_ascii=False, indent=2).encode('utf-8')
            filename = f'records_export{date_suffix}_{datetime.now().strftime("%Y%m%d_%H%M%S")}.json'
            mime = 'application/json'
        elif format_type == 'csv':
            lines = ['时间,用户文本,情绪,置信度,AI回复']
            for r in records:
                emo_label = r.get('emotion_label') or r.get('emotion', '')
                conf_pct = f"{round(r.get('confidence', 0) * 100, 1)}%"
                row = [
                    r.get('datetime_str', ''),
                    '"' + r.get('user_text', '').replace('"', '""') + '"',
                    emo_label,
                    conf_pct,
                    '"' + r.get('reply_text', '').replace('"', '""') + '"'
                ]
                lines.append(','.join(row))
            content = '\n'.join(lines).encode('utf-8-sig')
            filename = f'records_export{date_suffix}_{datetime.now().strftime("%Y%m%d_%H%M%S")}.csv'
            mime = 'text/csv'
        else:
            content = b''
            filename = ''
            mime = ''
        return filename, mime, content

    def get_audio_path(self, filename: str) -> Optional[str]:
        filepath = self.audio_dir / filename
        if filepath.exists():
            return str(filepath)
        return None


class AudioFeatureExtractor:
    @staticmethod
    def extract_from_wav_bytes(wav_data: bytes) -> Dict:
        try:
            import io
            with wave.open(io.BytesIO(wav_data), 'rb') as wf:
                n_channels = wf.getnchannels()
                sample_width = wf.getsampwidth()
                sample_rate = wf.getframerate()
                n_frames = wf.getnframes()
                raw = wf.readframes(n_frames)

            if sample_width == 2:
                samples = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
            elif sample_width == 1:
                samples = (np.frombuffer(raw, dtype=np.uint8).astype(np.float32) - 128) / 128.0
            else:
                samples = np.zeros(1000)

            if n_channels > 1:
                samples = samples[::n_channels]

            return AudioFeatureExtractor._calc_features(samples, sample_rate)
        except Exception as e:
            logger.error(f'音频特征提取失败: {e}')
            return {
                'pitch_mean': 150.0, 'pitch_std': 15.0,
                'volume_mean': 0.1, 'volume_std': 0.05,
                'speech_rate': 3.0, 'duration': 0.0
            }

    @staticmethod
    def extract_from_float_array(samples: np.ndarray, sample_rate: int = 16000) -> Dict:
        return AudioFeatureExtractor._calc_features(samples, sample_rate)

    @staticmethod
    def _calc_features(samples: np.ndarray, sample_rate: int) -> Dict:
        if len(samples) == 0:
            return {
                'pitch_mean': 150.0, 'pitch_std': 0.0,
                'volume_mean': 0.0, 'volume_std': 0.0,
                'speech_rate': 0.0, 'duration': 0.0
            }

        duration = len(samples) / sample_rate
        energy = np.abs(samples)
        volume_mean = float(np.mean(energy))
        volume_std = float(np.std(energy))

        frame_size = int(sample_rate * 0.025)
        hop_size = int(sample_rate * 0.01)
        pitches = []
        voiced_frames = 0

        for i in range(0, len(samples) - frame_size, hop_size):
            frame = samples[i:i + frame_size].astype(np.float64)
            frame_energy = np.sum(frame ** 2)
            if frame_energy < 1e-6:
                continue

            voiced_frames += 1
            autocorr = np.correlate(frame, frame, mode='full')
            autocorr = autocorr[len(autocorr) // 2:]
            min_lag = int(sample_rate / 400)
            max_lag = int(sample_rate / 70)
            if len(autocorr) > max_lag:
                segment = autocorr[min_lag:max_lag]
                peak_idx = np.argmax(segment) + min_lag
                if peak_idx > 0 and autocorr[peak_idx] > autocorr[0] * 0.3:
                    pitch = sample_rate / peak_idx
                    pitches.append(pitch)

        if pitches:
            pitch_mean = float(np.mean(pitches))
            pitch_std = float(np.std(pitches))
        else:
            pitch_mean = 150.0
            pitch_std = 0.0

        speech_rate = voiced_frames / max(duration, 0.01) if duration > 0 else 0.0

        return {
            'pitch_mean': round(pitch_mean, 2),
            'pitch_std': round(pitch_std, 2),
            'volume_mean': round(volume_mean, 4),
            'volume_std': round(volume_std, 4),
            'speech_rate': round(speech_rate, 2),
            'duration': round(duration, 3)
        }
