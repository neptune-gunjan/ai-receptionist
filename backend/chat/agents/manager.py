from __future__ import annotations


import logging
import os


from google import genai


from .base import BaseAgent

from .receptionist import ReceptionistAgent

from .call_analyzer import CallAnalyzerAgent

from .call_summary import SummaryAgent


from .schemas import (
    BusinessContext,
    CallReport,
    CallSummary
)



logger = logging.getLogger(__name__)





class AgentManager:

    """
    Central controller for AI Voice Receptionist.


    Complete lifecycle:


    1. ReceptionistAgent

        Business Information
                |
                |
                v

        BusinessContext



    2. Voice Conversation

        Customer Call
                |
                |
                v

        Gemini Live Receptionist



    3. CallAnalyzerAgent

        Transcript
                |
                |
                v

        CallReport



    4. SummaryAgent

        CallReport
                |
                |
                v

        CallSummary

    """



    def __init__(
        self,
        session_id:str="default"
    ):


        self.session_id=session_id


        self.agents:dict[str,BaseAgent]={}


        self.gemini_client = (
            self.create_gemini_client()
        )





    # =====================================================
    # PHASE 1
    # Business setup before calls
    # =====================================================


    async def prepare_business(

        self,

        business_info:str

    )->BusinessContext:


        """
        Prepare AI receptionist knowledge.


        Example:


        Input:

        "ABC Dental Clinic.
        Open 10 AM - 8 PM.
        Provides dental cleaning."


        Output:


        BusinessContext(

            business_name="ABC Dental Clinic",

            services=[
                "Dental cleaning"
            ]

        )

        """



        receptionist = ReceptionistAgent(

            gemini_client=self.gemini_client

        )


        self.agents["receptionist"] = receptionist



        context = await receptionist.run_with_guardrails(

            business_info

        )



        return context







    # =====================================================
    # PHASE 2
    # Analyze completed customer call
    # =====================================================


    async def analyze_call(

        self,

        transcript:list,

        live_notes:dict,

        context:BusinessContext

    )->CallReport:


        """
        Analyze customer conversation.


        Detect:

        - Customer intent
        - Sentiment
        - Required service
        - Urgency
        - Booking requirement
        - Human escalation

        """



        analyzer = CallAnalyzerAgent(

            gemini_client=self.gemini_client,

            business_context=context

        )



        self.agents["call_analyzer"] = analyzer



        report = await analyzer.run_with_guardrails(

            transcript,

            live_notes,

            context

        )


        return report








    # =====================================================
    # PHASE 3
    # Generate final call summary
    # =====================================================


    async def summarize_call(

        self,

        context:BusinessContext,

        report:CallReport

    )->CallSummary:


        """
        Creates final business summary.


        Example:


        {
            "customer_name":"Rahul",

            "purpose":
            "Appointment booking",

            "next_action":
            "Call customer tomorrow"

        }

        """



        summarizer = SummaryAgent(

            gemini_client=self.gemini_client

        )


        self.agents["summary"] = summarizer



        summary = await summarizer.run_with_guardrails(

            context,

            report

        )


        return summary








    # =====================================================
    # Monitoring
    # =====================================================


    def health_report(self):


        return {


            "session_id":
            self.session_id,


            "agents":{


                name:
                agent.health_report()


                for name,agent

                in self.agents.items()

            }

        }







    # =====================================================
    # Gemini Client
    # =====================================================


    def create_gemini_client(self):


        api_key = (

            os.getenv(
                "GEMINI_API_KEY",
                ""
            )

            .strip()

            .strip('"')

            .strip("'")

        )


        if not api_key:


            raise RuntimeError(
                "GEMINI_API_KEY missing"
            )



        return genai.Client(

            api_key=api_key

        )