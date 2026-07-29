from __future__ import annotations

import logging
import os

from google import genai
from google.genai import types

from .base import BaseAgent
from .schemas import CallReport, CallContext, BusinessContext


logger = logging.getLogger(__name__)


_GEMINI_MODEL = os.getenv(
    "GEMINI_MODEL",
    "gemini-2.0-flash"
)



_SUMMARY_SYSTEM = """
You are an AI receptionist call analyst.

Analyze a customer phone conversation.

Your job:
- Understand customer intent
- Summarize conversation
- Extract customer requirements
- Identify sales opportunity
- Detect follow-up requirement
- Detect appointment booking


Return ONLY valid JSON.

Format:

{
 "intent":"",
 
 "summary":"",

 "key_points":[],

 "customer_requirements":[],

 "interested_service":"",

 "lead_created":true,

 "sales_stage":"new",

 "estimated_value":null,

 "appointment_booked":false,

 "appointment_details":{},

 "sentiment":"positive",

 "callback_required":false,

 "followup_reason":"",

 "escalated":false,

 "escalation_reason":""
}


Rules:

- Never invent customer information.
- Use empty values if information is missing.
- Extract only from conversation.
- Be concise.
- If customer wants human support mark escalated=true.
- If customer shows buying interest create lead.
"""


def build_summary_prompt(
    business: BusinessContext,
    call: CallContext
) -> str:


    return f"""

{_SUMMARY_SYSTEM}


BUSINESS INFORMATION:

Business:
{business.business_name}


Services:

{business.services}


Working Hours:

{business.working_hours}



CUSTOMER CALL:

Customer Name:

{call.caller_name}


Phone:

{call.caller_phone}


Intent:

{call.intent}



Conversation:

{format_conversation(
    call.conversation_history
)}


Generate final call report JSON.

"""



def format_conversation(history:list[dict]) -> str:

    messages=[]


    for item in history:

        role=item.get(
            "role",
            ""
        )

        text=item.get(
            "content",
            ""
        )


        if role=="user":

            messages.append(
                f"Customer: {text}"
            )


        elif role=="assistant":

            messages.append(
                f"AI Receptionist: {text}"
            )


    return "\n".join(messages)




class CallSummaryAgent(BaseAgent):


    """
    Post-call summary agent.

    Converts customer conversation into
    business actionable report.

    Output:

    CallReport

    """


    name="call_summary"


    timeout_seconds=10


    max_retries=1



    def __init__(
        self,
        gemini_client:genai.Client
    ):

        super().__init__()

        self.gemini=gemini_client



    async def _execute(
        self,
        business_context:BusinessContext,
        call_context:CallContext
    )->CallReport:



        prompt = build_summary_prompt(
            business_context,
            call_context
        )



        response = await self.gemini.aio.models.generate_content(

            model=_GEMINI_MODEL,

            contents=prompt,

            config=types.GenerateContentConfig(

                temperature=0.1,

                max_output_tokens=2000,

                response_mime_type=
                "application/json"

            )

        )



        from .call_analyzer import parse_json


        data=parse_json(
            response.text
        )



        report=CallReport(

            call_id=
            call_context.call_id,


            customer_name=
            call_context.caller_name,


            customer_phone=
            call_context.caller_phone,


            intent=
            data.get(
                "intent",
                ""
            ),


            summary=
            data.get(
                "summary",
                ""
            ),


            key_points=
            data.get(
                "key_points",
                []
            ),


            customer_requirements=
            data.get(
                "customer_requirements",
                []
            ),


            interested_service=
            data.get(
                "interested_service",
                ""
            ),


            lead_created=
            data.get(
                "lead_created",
                False
            ),


            sales_stage=
            data.get(
                "sales_stage",
                "new"
            ),


            estimated_value=
            data.get(
                "estimated_value"
            ),


            appointment_booked=
            data.get(
                "appointment_booked",
                False
            ),


            appointment_details=
            data.get(
                "appointment_details",
                {}
            ),


            sentiment=
            data.get(
                "sentiment",
                "neutral"
            ),


            callback_required=
            data.get(
                "callback_required",
                False
            ),


            followup_reason=
            data.get(
                "followup_reason",
                ""
            ),


            escalated=
            data.get(
                "escalated",
                False
            ),


            escalation_reason=
            data.get(
                "escalation_reason",
                ""
            ),


            report_status=
            "completed"

        )



        logger.info(

            "[CallSummary] %s -> %s",

            report.customer_name,

            report.intent

        )


        return report




    def _fallback(
        self,
        *args,
        **kwargs
    )->CallReport:


        call_context = kwargs.get(
            "call_context"
        )


        return CallReport(

            call_id=
            getattr(
                call_context,
                "call_id",
                ""
            ),


            summary=
            "Automatic call summary failed.",


            report_status=
            "fallback_used"

        )