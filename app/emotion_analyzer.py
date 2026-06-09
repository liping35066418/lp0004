import re
from typing import Dict, Tuple, Optional
from .utils import logger, get_config


EMOTION_LABELS = {
    'happy': '开心',
    'neutral': '平淡',
    'irritated': '烦躁',
    'depressed': '低落'
}

EMOTION_EMOJIS = {
    'happy': '😄',
    'neutral': '😐',
    'irritated': '😤',
    'depressed': '😢'
}


class EmotionAnalyzer:
    def __init__(self):
        config = get_config()
        emotion_cfg = config.get('emotion', {})
        self.sensitivity = emotion_cfg.get('sensitivity', 0.6)
        self.keywords = emotion_cfg.get('keywords', {
            'happy': [], 'irritated': [], 'depressed': []
        })

    def set_sensitivity(self, value: float):
        self.sensitivity = max(0.1, min(1.0, value))
        logger.info(f'情绪识别灵敏度已调整为: {self.sensitivity}')

    def update_keywords(self, emotion: str, keywords: list):
        if emotion in self.keywords:
            self.keywords[emotion] = keywords
            logger.info(f'更新情绪关键词 [{emotion}]: {len(keywords)} 个')

    def analyze_text(self, text: str, return_detail: bool = False) -> Tuple[str, Dict[str, float]]:
        if not text or not text.strip():
            result = 'neutral', {'happy': 0.1, 'neutral': 0.7, 'irritated': 0.1, 'depressed': 0.1}
            if return_detail:
                return result[0], result[1], {'hit_keywords': {}, 'raw_scores': result[1]}
            return result

        text_lower = text.lower()
        scores = {'happy': 0.0, 'irritated': 0.0, 'depressed': 0.0}
        hit_keywords = {}

        for emotion, words in self.keywords.items():
            if emotion not in scores:
                continue
            hit_count = 0
            hit_list = []
            for kw in words:
                if kw and kw in text_lower:
                    cnt = text_lower.count(kw)
                    hit_count += cnt
                    hit_list.append({'keyword': kw, 'count': cnt})
            scores[emotion] = min(1.0, hit_count * 0.4 * self.sensitivity)
            if hit_list:
                hit_keywords[emotion] = hit_list

        exclamation_count = text.count('!') + text.count('！')
        question_count = text.count('?') + text.count('？')
        repeat_chars = self._detect_repeat_chars(text)

        if exclamation_count >= 2:
            if scores['irritated'] > 0:
                scores['irritated'] = min(1.0, scores['irritated'] + 0.2 * self.sensitivity)
            elif scores['happy'] > 0:
                scores['happy'] = min(1.0, scores['happy'] + 0.15 * self.sensitivity)

        if repeat_chars >= 3:
            if scores['irritated'] > 0 or scores['depressed'] > 0:
                scores['irritated'] = min(1.0, scores['irritated'] + 0.2 * self.sensitivity)
                scores['depressed'] = min(1.0, scores['depressed'] + 0.15 * self.sensitivity)
            else:
                scores['happy'] = min(1.0, scores['happy'] + 0.1 * self.sensitivity)

        total_specific = sum(scores.values())
        raw_scores = dict(scores)
        if total_specific < 0.15 * self.sensitivity:
            scores['neutral'] = 0.7
        else:
            scores['neutral'] = max(0.0, 1.0 - total_specific)

        total = sum(scores.values())
        if total > 0:
            normalized = {k: round(v / total, 3) for k, v in scores.items()}
        else:
            normalized = {'happy': 0.1, 'neutral': 0.7, 'irritated': 0.1, 'depressed': 0.1}

        final_emotion = max(normalized, key=normalized.get)

        if return_detail:
            detail = {
                'hit_keywords': hit_keywords,
                'raw_scores': {k: round(v, 3) for k, v in raw_scores.items()},
                'exclamation_count': exclamation_count,
                'question_count': question_count,
                'repeat_chars': repeat_chars,
                'sensitivity': self.sensitivity
            }
            return final_emotion, normalized, detail
        return final_emotion, normalized

    def analyze_audio_features(self, features: Dict) -> Dict[str, float]:
        """基于音频声学特征的粗略情绪倾向（辅助判断）"""
        result = {'happy': 0.0, 'neutral': 0.5, 'irritated': 0.0, 'depressed': 0.0}

        pitch_std = features.get('pitch_std', 0)
        pitch_mean = features.get('pitch_mean', 0)
        volume_std = features.get('volume_std', 0)
        volume_mean = features.get('volume_mean', 0)
        speech_rate = features.get('speech_rate', 0)

        if pitch_std > 30:
            result['happy'] += 0.15 * self.sensitivity
        if pitch_mean > 180:
            result['happy'] += 0.1 * self.sensitivity
            result['irritated'] += 0.1 * self.sensitivity
        if volume_std > 0.15:
            result['irritated'] += 0.15 * self.sensitivity
        if volume_mean < 0.08:
            result['depressed'] += 0.2 * self.sensitivity
        if speech_rate > 6:
            result['irritated'] += 0.1 * self.sensitivity
        if speech_rate < 2:
            result['depressed'] += 0.15 * self.sensitivity

        total = sum(result.values())
        if total > 0:
            result = {k: round(v / total, 3) for k, v in result.items()}

        return result

    def combined_analysis(self, text: str, audio_features: Optional[Dict] = None) -> Tuple[str, Dict]:
        text_emotion, text_scores = self.analyze_text(text)

        if audio_features:
            audio_scores = self.analyze_audio_features(audio_features)
            merged = {}
            for k in text_scores:
                merged[k] = round(text_scores[k] * 0.7 + audio_scores.get(k, 0) * 0.3, 3)
            total = sum(merged.values())
            if total > 0:
                merged = {k: round(v / total, 3) for k, v in merged.items()}
            final = max(merged, key=merged.get)
            return final, merged

        return text_emotion, text_scores

    @staticmethod
    def _detect_repeat_chars(text: str) -> int:
        max_repeat = 0
        current_repeat = 1
        for i in range(1, len(text)):
            if text[i] == text[i - 1]:
                current_repeat += 1
                max_repeat = max(max_repeat, current_repeat)
            else:
                current_repeat = 1
        return max_repeat

    @staticmethod
    def get_label(emotion_key: str) -> str:
        return EMOTION_LABELS.get(emotion_key, '未知')

    @staticmethod
    def get_emoji(emotion_key: str) -> str:
        return EMOTION_EMOJIS.get(emotion_key, '🤔')
