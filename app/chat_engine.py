import random
from typing import List, Dict
from .utils import logger, load_json, save_json, get_config, BASE_DIR


class ChatEngine:
    def __init__(self):
        config = get_config()
        self.scripts_path = BASE_DIR / config.get('storage', {}).get('scripts_file', 'data/scripts.json')
        self.scripts_data = load_json(str(self.scripts_path), {'scripts': {}})
        self.scripts = self.scripts_data.get('scripts', {})
        self._ensure_default_scripts()

    def _ensure_default_scripts(self):
        defaults = {
            'happy': ['听到你开心我也很开心呢！'],
            'neutral': ['嗯嗯，我在听呢。'],
            'irritated': ['别生气啦，深呼吸～'],
            'depressed': ['抱抱你，一切都会好起来的。'],
            'default': ['你好呀！想聊点什么呢？']
        }
        changed = False
        for emo, replies in defaults.items():
            if emo not in self.scripts or len(self.scripts[emo]) == 0:
                self.scripts[emo] = replies
                changed = True
        if changed:
            self._save_scripts()

    def _save_scripts(self):
        self.scripts_data['scripts'] = self.scripts
        save_json(str(self.scripts_path), self.scripts_data)

    def get_reply(self, emotion: str, user_text: str = '') -> Dict:
        pool = self.scripts.get(emotion, [])
        if not pool:
            pool = self.scripts.get('default', ['嗯嗯，我知道了'])

        reply_text = random.choice(pool)
        reply_text = self._personalize_reply(reply_text, user_text, emotion)

        return {
            'text': reply_text,
            'emotion': emotion,
            'matched_emotion': emotion
        }

    def _personalize_reply(self, reply: str, user_text: str, emotion: str) -> str:
        if len(user_text) > 2 and random.random() < 0.3:
            snippet = user_text[:min(15, len(user_text))]
            if emotion == 'happy':
                prefixes = [f'关于「{snippet}」，', f'说到「{snippet}」，', '']
                reply = random.choice(prefixes) + reply
        return reply

    def get_all_scripts(self) -> Dict[str, List[str]]:
        return self.scripts

    def add_script(self, emotion: str, text: str) -> bool:
        if emotion not in self.scripts:
            self.scripts[emotion] = []
        if text and text not in self.scripts[emotion]:
            self.scripts[emotion].append(text.strip())
            self._save_scripts()
            logger.info(f'新增话术 [{emotion}]: {text[:30]}')
            return True
        return False

    def update_scripts(self, emotion: str, scripts: List[str]) -> bool:
        if emotion in self.scripts:
            self.scripts[emotion] = [s.strip() for s in scripts if s.strip()]
            self._save_scripts()
            logger.info(f'更新话术库 [{emotion}]: {len(self.scripts[emotion])} 条')
            return True
        return False

    def update_single_script(self, emotion: str, index: int, new_text: str) -> bool:
        if emotion in self.scripts and 0 <= index < len(self.scripts[emotion]):
            old_text = self.scripts[emotion][index]
            self.scripts[emotion][index] = new_text.strip()
            self._save_scripts()
            logger.info(f'更新话术 [{emotion}] #{index}: {old_text[:30]} -> {new_text[:30]}')
            return True
        return False

    def delete_script(self, emotion: str, index: int) -> bool:
        if emotion in self.scripts and 0 <= index < len(self.scripts[emotion]):
            removed = self.scripts[emotion].pop(index)
            self._save_scripts()
            logger.info(f'删除话术 [{emotion}] #{index}: {removed[:30]}')
            return True
        return False

    def get_supported_emotions(self) -> List[str]:
        return list(self.scripts.keys())
