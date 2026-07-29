from __future__ import annotations


import json
import logging
import os
import re


from google import genai
from google.genai import types


from .base import BaseAgent
from .schemas import CallReport



logger=logging.getLogger(__name__)



MODEL=os.getenv(
    "GEMINI_MODEL",
    "gemini-2.0-flash"
)



CALL_ANALYSIS_PROMPT="""

You are an AI receptionist call analyzer.

Analyze the customer conversation.

Return ONLY JSON.

Format:

{

"caller_name":"",

"intent":
"",

"sentiment":
"",

"customer_details":
{
"name":"",
"phone":"",
"email":""
},


"appointment_requested":false,


"transfer_required":false,


"summary":"",


"action_required":"",


"important_points":[]

}


Intent examples:

- enquiry
- appointment
- complaint
- support
- sales
- callback
- unknown


Rules:

- Never invent information.
- Extract only from conversation.
- If information missing use empty string.
"""



class CallAnalyzerAgent(BaseAgent):


    name="call-analyzer"


    timeout_seconds=15


    max_retries=2



    def __init__(
        self,
        gemini_client:genai.Client
    ):


        super().__init__()

        self.gemini=gemini_client




    async def _execute(
        self,
        transcript:list
    )->CallReport:



        prompt=f"""

{CALL_ANALYSIS_PROMPT}


Conversation:


{self.format_transcript(transcript)}

"""


        response=await self.gemini.aio.models.generate_content(

            model=MODEL,

            contents=prompt,


            config=types.GenerateContentConfig(

                temperature=0.1,

                max_output_tokens=1500,

                response_mime_type="application/json"

            )

        )



        data=self.parse_json(
            response.text
        )


        return CallReport(

            caller_name=
            data.get(
                "caller_name",
                ""
            ),


            intent=
            data.get(
                "intent",
                "unknown"
            ),


            sentiment=
            data.get(
                "sentiment",
                "neutral"
            ),


            summary=
            data.get(
                "summary",
                ""
            ),


            action_required=
            data.get(
                "action_required",
                ""
            ),


            appointment_booked=
            data.get(
                "appointment_requested",
                False
            ),


            transfer_required=
            data.get(
                "transfer_required",
                False
            ),


            important_points=
            data.get(
                "important_points",
                []

            )


        )





    def _fallback(
        self,
        transcript=None,
        **kwargs
    ):


        return CallReport(

            intent="unknown",

            sentiment="neutral",

            summary=
            "Call analysis failed. Manual review required.",

            status="fallback_used"

        )




    @staticmethod
    def format_transcript(
        transcript
    ):


        lines=[]


        for msg in transcript:


            role=msg.get(
                "role"
            )


            content=msg.get(
                "content"
            )


            if role=="user":

                lines.append(
                    f"Customer: {content}"
                )


            elif role=="assistant":

                lines.append(
                    f"Receptionist AI: {content}"
                )


        return "\n".join(lines)




    @staticmethod
    def parse_json(
        text
    ):


        text=text.strip()


        text=re.sub(
            r"```json|```",
            "",
            text
        )


        start=text.find("{")

        end=text.rfind("}")


        if start!=-1:

            text=text[start:end+1]


        return json.loads(text)