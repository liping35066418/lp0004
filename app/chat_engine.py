import random
from typing import List, Dict
from .utils import logger, load_json, save_json, get_config, BASE_DIR


SCENE_MODES = {
    'casual_chitchat': {
        'label': '日常闲聊',
        'icon': '💬',
        'theme': {
            'primary': '#667eea',
            'secondary': '#764ba2',
            'gradient': 'linear-gradient(135deg, #667eea 0%, #764ba2 100%)'
        },
        'style_prefixes': {
            'happy': ['哇塞！', '太棒了！', '哈哈！'],
            'neutral': ['嗯嗯，', '好的，', '明白啦，'],
            'irritated': ['哎呀，', '好啦好啦，', '别着急，'],
            'depressed': ['别担心，', '没事的，', '会好起来的，'],
            'default': ['哈哈，', '嗯嗯，', '']
        }
    },
    'mood_treehole': {
        'label': '心情树洞',
        'icon': '🌳',
        'theme': {
            'primary': '#8b5cf6',
            'secondary': '#a78bfa',
            'gradient': 'linear-gradient(135deg, #8b5cf6 0%, #a78bfa 100%)'
        },
        'style_prefixes': {
            'happy': ['我能感受到你的快乐～', '真好呀，', '你的开心我收到了，'],
            'neutral': ['我在听呢，', '我理解你的感受，', '继续说吧，'],
            'irritated': ['我懂你的烦躁，', '我能感受到你的情绪，', '生气是正常的，'],
            'depressed': ['抱抱你～', '我陪着你，', '有我在呢，'],
            'default': ['我在听，', '说出来吧，', '']
        }
    },
    'fun_qa': {
        'label': '趣味问答',
        'icon': '🎮',
        'theme': {
            'primary': '#f97316',
            'secondary': '#fb923c',
            'gradient': 'linear-gradient(135deg, #f97316 0%, #fb923c 100%)'
        },
        'style_prefixes': {
            'happy': ['吼吼！', '太棒啦～', '哟哟哟，'],
            'neutral': ['哦～', '有意思！', '这个嘛，'],
            'irritated': ['哎哟喂，', '淡定淡定～', '哈哈消消气，'],
            'depressed': ['哎呀呀，', '别酱紫嘛～', '打起精神来，'],
            'default': ['嘿嘿，', '哟～', '']
        }
    }
}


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

    def get_reply(self, emotion: str, user_text: str = '', scene_mode: str = 'casual_chitchat') -> Dict:
        pool = self.scripts.get(emotion, [])
        if not pool:
            pool = self.scripts.get('default', ['嗯嗯，我知道了'])

        reply_text = random.choice(pool)
        reply_text = self._personalize_reply(reply_text, user_text, emotion, scene_mode)

        return {
            'text': reply_text,
            'emotion': emotion,
            'matched_emotion': emotion,
            'scene_mode': scene_mode
        }

    def _personalize_reply(self, reply: str, user_text: str, emotion: str, scene_mode: str) -> str:
        scene_config = SCENE_MODES.get(scene_mode, SCENE_MODES['casual_chitchat'])
        style_prefixes = scene_config['style_prefixes'].get(emotion, [''])

        if len(user_text) > 2 and random.random() < 0.3:
            snippet = user_text[:min(15, len(user_text))]
            if emotion == 'happy':
                prefixes = [f'关于「{snippet}」，', f'说到「{snippet}」，', '']
                reply = random.choice(prefixes) + reply

        if random.random() < 0.6 and style_prefixes:
            prefix = random.choice(style_prefixes)
            if not reply.startswith(prefix[:3]):
                reply = prefix + reply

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

    @staticmethod
    def get_scene_modes() -> Dict:
        return SCENE_MODES
