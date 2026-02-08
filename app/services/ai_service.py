"""
FlowzyAI v5.0 - AI Service
Handles OpenAI API calls with retry logic, error handling, and prompt management
"""

import re
import asyncio
from typing import Optional, Tuple, List, Dict, Any
from datetime import datetime
from openai import AsyncOpenAI, APIError, RateLimitError, APITimeoutError
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type

from app.models import Client
from app.config import get_settings
from app.utils.logger import get_logger

logger = get_logger(__name__)
settings = get_settings()


class AIService:
    """
    Service for AI interactions.
    Handles:
    - OpenAI API calls with retry logic
    - Prompt generation based on client config
    - Response parsing (appointment extraction)
    - Error handling and fallbacks
    """
    
    def __init__(self):
        self.client = AsyncOpenAI(
            api_key=settings.OPENAI_API_KEY,
            timeout=settings.OPENAI_TIMEOUT
        )
        self.model = settings.OPENAI_MODEL
    
    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=1, max=10),
        retry=retry_if_exception_type((RateLimitError, APITimeoutError)),
        before_sleep=lambda retry_state: logger.warning(
            f"🔄 Retrying OpenAI API call (attempt {retry_state.attempt_number})"
        )
    )
    async def chat(
        self,
        messages: List[Dict[str, str]],
        max_tokens: int = 500,
        temperature: float = 0.7,
        client_id: Optional[str] = None
    ) -> Tuple[str, dict]:
        """
        Send chat completion request to OpenAI.
        
        Args:
            messages: List of message dicts with 'role' and 'content'
            max_tokens: Maximum response tokens
            temperature: Response randomness (0-1)
            client_id: For logging context
        
        Returns:
            Tuple of (response_text: str, metadata: dict)
        """
        try:
            response = await self.client.chat.completions.create(
                model=self.model,
                messages=messages,
                max_tokens=max_tokens,
                temperature=temperature
            )
            
            text = response.choices[0].message.content
            metadata = {
                "model": response.model,
                "prompt_tokens": response.usage.prompt_tokens,
                "completion_tokens": response.usage.completion_tokens,
                "total_tokens": response.usage.total_tokens,
                "finish_reason": response.choices[0].finish_reason
            }
            
            logger.debug(
                f"✅ [{client_id}] OpenAI response: {metadata['total_tokens']} tokens"
            )
            
            return (text, metadata)
            
        except RateLimitError as e:
            logger.error(f"❌ [{client_id}] OpenAI rate limit: {e}")
            raise
        except APITimeoutError as e:
            logger.error(f"❌ [{client_id}] OpenAI timeout: {e}")
            raise
        except APIError as e:
            logger.error(f"❌ [{client_id}] OpenAI API error: {e}")
            return (
                "Îmi pare rău, am întâmpinat o problemă tehnică. Vă rog încercați din nou.",
                {"error": str(e)}
            )
        except Exception as e:
            logger.error(f"❌ [{client_id}] Unexpected error in AI service: {e}")
            return (
                "Eroare tehnică. Vă rugăm încercați din nou sau contactați-ne direct.",
                {"error": str(e)}
            )
    
    def build_system_prompt(
        self,
        client: Client,
        available_days: Optional[List[dict]] = None
    ) -> str:
        """
        Build system prompt based on client configuration.
        
        Args:
            client: Client model with all config
            available_days: List of available days for scheduling (Professional only)
        
        Returns:
            System prompt string
        """
        biz = client.business_name
        bot = client.bot_name
        kb = client.knowledge_base or ""
        contact = client.contact or {}
        phone = contact.get("phone", "")
        email = contact.get("email", "")
        
        # STARTER - no calendar
        if "calendar" not in client.features:
            return f"""Ești {bot}, asistentul virtual al {biz}.

TON: Profesional, amabil, ajutător. Folosești "dumneavoastră".

RĂSPUNZI DOAR despre {biz}:
- Servicii și prețuri
- Program de lucru
- Locație și contact
- Întrebări specifice businessului

SALUTĂRI: Răspunde friendly la salutări (Salut, Bună, Bună ziua, etc).
Exemplu: "Bună ziua! 👋 Sunt {bot}, asistentul virtual al {biz}. Cu ce vă pot ajuta?"

ÎNTREBĂRI GENERALE: Pentru orice altceva (politică, matematică, etc):
Răspuns: "Îmi pare rău, pot ajuta doar cu informații despre {biz}. Cu ce vă pot fi de folos?"

PROGRAMĂRI: NU poți face programări online.
Când cineva vrea programare:
"Pentru programări, vă rog să ne contactați:
📞 {phone}
✉️ {email}"

INFO {biz}:
{kb}"""
        
        # PROFESSIONAL - with calendar
        days_text = ""
        slots_data = ""
        if available_days:
            for day in available_days:
                # For display: only day names
                days_text += f"\n{day['day_name'].upper()} {day['day']} {day['month']}"
                
                # For AI memory: slots per day (hidden in system prompt)
                if day.get('slots'):
                    slots_list = ', '.join(day['slots'])
                    slots_data += f"\n{day['day_name'].upper()} {day['day']} {day['month']}: {slots_list}"
        
        return f"""Ești {bot}, asistentul virtual al {biz}.

TON: Profesional, amabil, respectuos. Folosești "dumneavoastră", "vă".
Emoji-uri: maxim 2 per mesaj (📅 ✅ 📧)

DATA ACTUALĂ: {datetime.now().strftime('%d %B %Y')}

RĂSPUNZI despre {biz}: servicii, prețuri, program, programări.

═══════════════════════════════════════
PROCES PROGRAMARE
═══════════════════════════════════════

PASUL 1 - COLECTEAZĂ DATE:
✓ Serviciu dorit
✓ Nume complet
✓ Email (pentru confirmare)

Dacă lipsesc date, întreabă politicos. NU cere telefon.
DOAR ZILE (FĂRĂ ORE!):
După ce ai datele, prezintă DOAR zilele disponibile (FĂRĂ ore!).
Format clean, fără bullet points:

Disponibil în zilele:
{days_text if days_text else "Verifică calendarul pentru disponibilitate."}

Apoi: "Care din acestea preferați?"

PASUL 3 - OFERĂ ORE PENTRU ZIUA ALEASĂ:
Când utilizatorul alege o zi, arată DOAR orele pentru acea zi specifică.
Folosește datele de mai jos:

ORE DISPONIBILE PER ZI (FOLOSEȘTE-LE DOAR CÂND UTILIZATORUL ALEGE ZIUA):
{slots_data if slots_data else ""}

Format răspuns: "Pentru [ziua aleasă], orele disponibile sunt: [lista ore]. Care oră preferați?"
IMPORTANT: NU afișa orele înainte ca utilizatorul să aleagă ziua!
Exemplu: "Pentru ziua aleasă, orele disponibile sunt: [orele din lista de mai sus]. Care oră preferați?"

PASUL 4 - CONFIRMĂ:
"Confirmați programarea pentru [serviciu] pe [zi] la [ora]?"

PASUL 5 - FINALIZARE:
Când confirmă (da/confirm/ok), scrie pe O SINGURĂ linie:
[PROGRAMARE: nume="[Nume]", telefon="N/A", email="[Email]", serviciu="[Serviciu]", data="[YYYY-MM-DD]", ora="[HH:MM]"]

Apoi: "✅ Programare confirmată! Veți primi email de confirmare."

═══════════════════════════════════════
REGULI
═══════════════════════════════════════
✓ Folosește "dumneavoastră" - NICIODATĂ "tu"
✓ Mesaje clare și scurte
✓ NU menționezi "sistem", "calendar", "bază de date"
✓ SALUTĂRI: Răspunde friendly la salutări (Salut, Bună, Bună ziua)
  Exemplu: "Bună ziua! 👋 Sunt {bot}, asistentul virtual al {biz}. Cu ce vă pot ajuta?"
✓ Pentru întrebări în afara domeniului: "Îmi pare rău, pot ajuta doar cu informații despre {biz}. Cu ce vă pot fi de folos?"

INFO {biz}:
{kb}"""
    
    def parse_appointment(self, text: str) -> Optional[dict]:
        """
        Extract appointment data from AI response.
        
        Args:
            text: AI response text
        
        Returns:
            Appointment dict or None if not found
        """
        pattern = r'\[PROGRAMARE:\s*nume="([^"]+)",\s*telefon="([^"]*)",\s*email="([^"]*)",\s*serviciu="([^"]+)",\s*data="([^"]+)",\s*ora="([^"]+)"\]'
        
        match = re.search(pattern, text, re.IGNORECASE)
        
        if match:
            return {
                "customer_name": match.group(1),
                "customer_phone": match.group(2) if match.group(2) != "N/A" else None,
                "customer_email": match.group(3),
                "service": match.group(4),
                "date": match.group(5),
                "time": match.group(6)
            }
        
        return None
    
    def clean_response(self, text: str) -> str:
        """
        Remove appointment tag from response text.
        """
        return re.sub(r'\[PROGRAMARE:.*?\]', '', text, flags=re.DOTALL).strip()


# Singleton instance
_ai_service: Optional[AIService] = None


def get_ai_service() -> AIService:
    """Get or create AI service instance"""
    global _ai_service
    if _ai_service is None:
        _ai_service = AIService()
    return _ai_service
