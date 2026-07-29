from __future__ import annotations

import json
import logging
import os
import re

from google import genai
from google.genai import types

from .base import BaseAgent
from .schemas import BusinessContext


logger = logging.getLogger(__name__)


_GEMINI_MODEL = os.getenv(
    "GEMINI_MODEL",
    "gemini-2.0-flash"
)



_RECEPTIONIST_SYSTEM = """
You are an AI receptionist setup assistant.

Your responsibility is to understand business information
and prepare knowledge for an AI voice receptionist.

Extract ONLY information provided by the business owner.

Return ONLY valid JSON.

Schema:

{
 "business_name":"",
 "business_type":"",
 "business_description":"",

 "services":[],

 "location":"",

 "working_hours":"",

 "contact_number":"",

 "email":"",

 "pricing_information":"",

 "appointment_required":false,

 "payment_methods":[],

 "faq":[
    {
      "question":"",
      "answer":""
    }
 ],

 "call_handling_rules":[
    ""
 ],

 "escalation_rules":[
    ""
 ]
}



Rules:

1. Never create fake information.
2. Missing information must be empty.
3. FAQ answers must be based only on provided data.
4. Keep answers short and customer friendly.
5. Call handling rules should describe receptionist behaviour.
6. Escalation rules should mention when human support is required.

Example:

Customer:
"I want appointment"

AI should know:
- Is appointment available?
- Working hours
- Booking process

"""


class ReceptionistAgent(BaseAgent):


    """
    Phase 1 - AI Receptionist Setup Agent.


    Responsibilities:

    - Understand business details
    - Create business knowledge context
    - Prepare voice assistant behaviour
    - Store FAQ and escalation rules


    Flow:


    Business Owner Input
            |
            |
            v

    ReceptionistAgent
            |
            |
            v

    BusinessContext

            |
            |
            v

    Voice AI Assistant



    """


    name = "receptionist"

    timeout_seconds = 10

    max_retries = 2



    def __init__(
        self,
        gemini_client: genai.Client
    ):

        super().__init__()

        self.gemini = gemini_client



    async def _execute(
        self,
        business_info: str
    ) -> BusinessContext:


        if not business_info or len(
            business_info.strip()
        ) < 10:


            logger.warning(
                "[Receptionist] Invalid business information"
            )


            return self._fallback(
                business_info
            )



        prompt = f"""

{_RECEPTIONIST_SYSTEM}


Business Details:

{business_info[:5000]}

Generate JSON:

"""



        response = await self.gemini.aio.models.generate_content(

            model=_GEMINI_MODEL,

            contents=prompt,

            config=types.GenerateContentConfig(

                temperature=0.1,

                max_output_tokens=2500,

                response_mime_type="application/json",

                thinking_config=types.ThinkingConfig(
                    thinking_budget=0
                )

            )
        )



        data = self._parse_json(
            response.text
        )



        context = BusinessContext(

            business_name=data.get(
                "business_name",
                ""
            ),

            business_type=data.get(
                "business_type",
                ""
            ),

            description=data.get(
                "business_description",
                ""
            ),

            services=data.get(
                "services",
                []
            ),


            location=data.get(
                "location",
                ""
            ),


            working_hours=data.get(
                "working_hours",
                ""
            ),


            contact_number=data.get(
                "contact_number",
                ""
            ),


            email=data.get(
                "email",
                ""
            ),


            pricing_information=data.get(
                "pricing_information",
                ""
            ),


            appointment_required=data.get(
                "appointment_required",
                False
            ),


            payment_methods=data.get(
                "payment_methods",
                []
            ),


            faq=data.get(
                "faq",
                []
            ),


            call_rules=data.get(
                "call_handling_rules",
                []
            ),


            escalation_rules=data.get(
                "escalation_rules",
                []
            ),


            raw_business_info=business_info,


            receptionist_status="completed"

        )


        logger.info(
            "[Receptionist] Loaded business: %s",
            context.business_name
        )


        return context




    def _fallback(
        self,
        business_info:str=""
    ):


        return BusinessContext(

            raw_business_info=business_info,

            receptionist_status="fallback_used"

        )




    @staticmethod
    def _parse_json(
        text:str
    )->dict:


        """
        Safe Gemini JSON parser.

        Handles:

        {
          json
        }

        ```json
        {}
        ```
        """


        if not text:

            return {}



        text=text.strip()



        text=re.sub(
            r"```json|```",
            "",
            text
        )


        start=text.find("{")

        end=text.rfind("}")


        if start != -1 and end != -1:

            text=text[start:end+1]



        try:

            return json.loads(text)


        except Exception as error:

            logger.error(
                "JSON parsing failed %s",
                error
            )

            return {}