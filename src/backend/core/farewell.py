import re
import unicodedata


def is_thanks(message):
    text = unicodedata.normalize('NFD', message.casefold()).replace('đ', 'd')
    words = re.findall(r'\w+', ''.join(c for c in text if not unicodedata.combining(c)))
    return bool(re.fullmatch(
        r'(?:(?:ok|oke|okay|roi|da|vang|minh|em|anh|chi|toi|xin|rat) )*'
        r'(?:cam on|camon|thanks?|thank you|tks|thx)'
        r'(?: (?:shop|ban|nhe|nha|nhi|a|nhieu|lam|rat|em|anh|chi|ad|bot|techzone|'
        r'vi da tu van|da tu van|da ho tro|hen gap lai|tam biet|bye|ok))*',
        ' '.join(words)))


def farewell(state, invite):
    answer = 'TechZone cảm ơn anh/chị đã trò chuyện cùng em!'
    if invite:
        answer += ('\nAnh/chị có thể dành chút thời gian chọn 👍 Hữu ích hoặc 👎 Không hữu ích '
                   'bên dưới từng câu trả lời để giúp em tư vấn tốt hơn không ạ?')
    answer += '\nChúc anh/chị một ngày vui vẻ. Tạm biệt và hẹn gặp lại anh/chị!'
    return {'stage': 'farewell', 'intent': 'thanks', 'answer': answer,
            'products': [], 'checks': [], 'requirements': state.get('sheet', {}),
            'can_add_to_cart': False}, state
