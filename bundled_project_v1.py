# === /home/lugia/code/soen490/real-book/backend/app/api/v1/routers/google_meet_integration.py ===
import hashlib 
import json 
import os 
import secrets 
import uuid 
from datetime import UTC ,date ,datetime ,time ,timedelta 
from typing import Any 
from zoneinfo import ZoneInfo 
from fastapi import APIRouter ,Cookie ,Depends ,HTTPException ,Query 
from fastapi .responses import RedirectResponse 
from google .api_core .exceptions import GoogleAPICallError 
from google .apps import meet_v2 
from google .auth .exceptions import RefreshError 
from google .auth .transport .requests import Request as GoogleRequest 
from google .oauth2 .credentials import Credentials 
from google_auth_oauthlib .flow import Flow 
from googleapiclient .discovery import build 
from googleapiclient .errors import HttpError 
from psycopg .errors import UniqueViolation 
from pydantic import AwareDatetime ,BaseModel ,EmailStr ,Field 
from app .api .versions import APIVersion ,api_prefix 
from app .auth import get_current_advisor 
from app .core .config import settings 
from app .core .security .token_cipher import InvalidToken ,decrypt_token ,encrypt_token 
from app .dependencies .db import get_connection 
from app .observability .logging_config import get_logger 
from app .services .booking_emails import (notify_advisor_booking ,notify_advisor_rescheduled ,notify_client_rescheduled ,send_booking_confirmation ,)
logger =get_logger ("google_meet_integration")
SCOPES =["https://www.googleapis.com/auth/meetings.space.created","https://www.googleapis.com/auth/calendar.app.created",]
OAUTH_STATE_COOKIE ="google_oauth_state"
OAUTH_STATE_MAX_AGE =600 
ORBIT_CALENDAR_NAME ="Orbit Meetings"
router =APIRouter (prefix ="/google-meet-integration",tags =["Google Meet Integration"],dependencies =[Depends (get_current_advisor )],)
OAUTH_STATE_COOKIE_PATH =f"{api_prefix (APIVersion .V1 )}{router .prefix }"
public_router =APIRouter (prefix ="/google-meet-integration",tags =["Google Meet Integration"],)
class MeetingCreate (BaseModel ):
    client_id :int =Field (gt =0 )
    title :str =Field (default ="Meeting",min_length =1 ,max_length =200 )
    start :AwareDatetime 
    duration_minutes :int =Field (default =60 ,ge =1 ,le =24 *60 )
class BookingCreate (BaseModel ):
    email :EmailStr 
    name :str =Field (min_length =1 ,max_length =200 )
    phone_number :str =Field (min_length =1 ,max_length =32 )
    title :str =Field (default ="Meeting",min_length =1 ,max_length =200 )
    start :AwareDatetime 
    duration_minutes :int =Field (default =60 ,ge =1 ,le =24 *60 )
    notes :str |None =Field (default =None ,max_length =2000 )
class PublicRescheduleRequest (BaseModel ):
    new_start :AwareDatetime 
BOOKING_TIME_ZONE =ZoneInfo ("America/New_York")
BOOKING_SLOT_LABELS =("09:30 AM","10:30 AM","11:15 AM","01:30 PM","02:45 PM","04:00 PM",)
@router .get ("/authorize")
def authorize ():
    flow =_build_flow ()
    authorization_url ,state =flow .authorization_url (access_type ="offline",prompt ="consent",)
    response =RedirectResponse (authorization_url )
    response .set_cookie (key =OAUTH_STATE_COOKIE ,value =f"{state }:{flow .code_verifier }",max_age =OAUTH_STATE_MAX_AGE ,httponly =True ,secure =os .environ .get ("COOKIE_SECURE","false").lower ()=="true",samesite ="lax",path =OAUTH_STATE_COOKIE_PATH ,)
    return response 
@router .get ("/oauth2callback")
def oauth2callback (code :str |None =None ,state :str |None =None ,error :str |None =None ,oauth_state :str =Cookie (default ="",alias =OAUTH_STATE_COOKIE ),advisor :dict [str ,int ]=Depends (get_current_advisor ),):
    stored_state ,_ ,code_verifier =oauth_state .partition (":")
    if error =="access_denied":
        raise HTTPException (status_code =403 ,detail ="Google authorization denied.")
    if error :
        raise HTTPException (status_code =400 ,detail ="Google authorization failed.")
    if not code or not state or not stored_state or state !=stored_state :
        raise HTTPException (status_code =400 ,detail ="Invalid OAuth state.")
    flow =_build_flow (state =state ,code_verifier =code_verifier )
    try :
        flow .fetch_token (code =code )
    except Exception :
        logger .exception ("Google OAuth token exchange failed")
        raise HTTPException (status_code =400 ,detail ="Google authorization failed.")from None 
    _save_credentials (advisor ["id"],flow .credentials )
    response =RedirectResponse (f"{api_prefix (APIVersion .V1 )}{router .url_path_for ('authorized')}",status_code =303 ,)
    response .delete_cookie (OAUTH_STATE_COOKIE ,path =OAUTH_STATE_COOKIE_PATH )
    return response 
@router .get ("/authorized")
def authorized ():
    return {"message":"Google authorization has been given."}
@router .get ("/status")
def connection_status (advisor :dict [str ,int ]=Depends (get_current_advisor )):
    return {"connected":_load_credentials (advisor ["id"])is not None }
@router .post ("/spaces",status_code =201 )
def create_space (advisor :dict [str ,int ]=Depends (get_current_advisor )):
    creds =_get_valid_credentials (advisor ["id"])
    try :
        client =meet_v2 .SpacesServiceClient (credentials =creds )
        space =client .create_space (request =meet_v2 .CreateSpaceRequest ())
    except GoogleAPICallError :
        logger .exception ("Google Meet space creation failed")
        raise HTTPException (status_code =502 ,detail ="Could not create Google Meet space.")from None 
    return {"name":space .name ,"meeting_uri":space .meeting_uri ,"meeting_code":space .meeting_code ,}
@router .post ("/meetings",status_code =201 )
def create_meeting (meeting :MeetingCreate ,advisor :dict [str ,int ]=Depends (get_current_advisor )):
    creds =_get_valid_credentials (advisor ["id"])
    event_body =_build_event_body (meeting .title ,meeting .start ,meeting .duration_minutes )
    meeting_id ,event =_schedule_calendar_event (creds ,advisor ["id"],meeting .client_id ,meeting .start ,meeting .duration_minutes ,event_body ,)
    return {"meeting_id":meeting_id ,"client_id":meeting .client_id ,"event_id":event ["id"],"title":event .get ("summary"),"start":event ["start"]["dateTime"],"end":event ["end"]["dateTime"],"meeting_uri":event .get ("hangoutLink"),"meeting_code":_meeting_code (event ),"calendar_link":event .get ("htmlLink"),}
@public_router .get ("/advisors")
def list_bookable_advisors ():
    with get_connection ()as conn ,conn .cursor ()as cur :
        cur .execute ("""
                SELECT a.id, a.username
                FROM t_advisors a
                JOIN google_oauth_credentials g ON g.advisor_id = a.id
                ORDER BY a.username, a.id
                """)
        rows =cur .fetchall ()
    return [{"id":row [0 ],"username":row [1 ]}for row in rows ]
@public_router .post ("/book/{advisor_id}",status_code =201 )
def book_meeting (advisor_id :int ,booking :BookingCreate ):
    if booking .start <=datetime .now (UTC ):
        raise HTTPException (status_code =422 ,detail ="Meeting must be in the future.")
    try :
        creds =_get_valid_credentials (advisor_id )
    except HTTPException :
        raise HTTPException (status_code =404 ,detail ="Advisor is not accepting bookings.")from None 
    client_id =_get_or_create_booking_client (advisor_id ,booking )
    raw_token =secrets .token_urlsafe (32 )
    token_hash =hashlib .sha256 (raw_token .encode ()).hexdigest ()
    manage_url =f"{settings .FRONTEND_URL .rstrip ('/')}/manage-booking/{raw_token }"
    description ="\n\nManage or reschedule this meeting: "+manage_url 
    if booking .notes :
        description =booking .notes +description 
    event_body =_build_event_body (booking .title ,booking .start ,booking .duration_minutes ,attendees =[{"email":booking .email ,"displayName":booking .name }],description =description ,)
    meeting_id ,event =_schedule_calendar_event (creds ,advisor_id ,client_id ,booking .start ,booking .duration_minutes ,event_body ,token_hash ,)
    meeting_uri =event .get ("hangoutLink")
    if not meeting_uri and event .get ("id"):
        meeting_uri =_get_calendar_event_meeting_uri (advisor_id ,event ["id"])
        if meeting_uri :
            with get_connection ()as conn ,conn .cursor ()as cur :
                cur .execute ("UPDATE t_meetings SET meeting_uri = %s WHERE id = %s",(meeting_uri ,meeting_id ),)
                conn .commit ()
    send_booking_confirmation (booking .email ,booking .name ,booking .start ,meeting_uri ,manage_url ,)
    notify_advisor_booking (meeting_id ,booking .start ,meeting_uri )
    return {"meeting_id":meeting_id ,"title":event .get ("summary"),"start":event ["start"]["dateTime"],"end":event ["end"]["dateTime"],"meeting_uri":meeting_uri ,"meeting_code":_meeting_code (event ),"reschedule_token":raw_token ,}
def _get_or_create_booking_client (advisor_id :int ,booking :BookingCreate )->int :
    with get_connection ()as conn ,conn .cursor ()as cur :
        cur .execute ("SELECT id, advisor_id FROM t_clients WHERE lower(email) = lower(%s)",(booking .email ,),)
        row =cur .fetchone ()
        if row is not None :
            if row [1 ]!=advisor_id :
                raise HTTPException (status_code =409 ,detail ="This email can't be used to book with this advisor.",)
            return row [0 ]
        try :
            cur .execute ("""
                    INSERT INTO t_clients (name, email, phone_number, advisor_id)
                    VALUES (%s, %s, %s, %s)
                    RETURNING id
                    """,(booking .name ,booking .email ,booking .phone_number ,advisor_id ),)
        except UniqueViolation :
            raise HTTPException (status_code =409 ,detail ="This phone number can't be used to book with this advisor.",)from None 
        client_id =cur .fetchone ()[0 ]
        conn .commit ()
    return client_id 
def _build_event_body (title :str ,start :datetime ,duration_minutes :int ,attendees :list [dict ]|None =None ,description :str |None =None ,)->dict :
    end =start +timedelta (minutes =duration_minutes )
    event_body :dict [str ,Any ]={"summary":title ,"start":{"dateTime":start .isoformat ()},"end":{"dateTime":end .isoformat ()},"conferenceData":{"createRequest":{"requestId":str (uuid .uuid4 ()),"conferenceSolutionKey":{"type":"hangoutsMeet"},}},}
    if attendees :
        event_body ["attendees"]=attendees 
    if description :
        event_body ["description"]=description 
    return event_body 
def _meeting_code (event :dict )->str |None :
    return event .get ("conferenceData",{}).get ("conferenceId")
def _schedule_calendar_event (creds :Credentials ,advisor_id :int ,client_id :int ,meeting_date :datetime ,duration_minutes :int ,event_body :dict ,reschedule_token_hash :str |None =None ,)->tuple [int ,dict ]:
    with get_connection ()as conn ,conn .cursor ()as cur :
        cur .execute ("SELECT 1 FROM t_clients WHERE id = %s AND advisor_id = %s",(client_id ,advisor_id ),)
        if cur .fetchone ()is None :
            raise HTTPException (status_code =404 ,detail ="Client not found.")
        cur .execute ("SELECT pg_advisory_xact_lock(%s, %s)",(26 ,advisor_id ))
        meeting_end =meeting_date +timedelta (minutes =duration_minutes )
        if _overlaps_scheduled_meeting (cur ,advisor_id ,meeting_date ,meeting_end ):
            raise HTTPException (status_code =409 ,detail ="Time slot is unavailable.")
        meeting_id ,event =_create_event_and_meeting (cur ,creds ,advisor_id ,client_id ,meeting_date ,duration_minutes ,event_body ,reschedule_token_hash ,)
        conn .commit ()
    return meeting_id ,event 
def _overlaps_scheduled_meeting (cur ,advisor_id :int ,start :datetime ,end :datetime )->bool :
    """Whether the advisor has a scheduled meeting overlapping [start, end)."""
    cur .execute ("""
        SELECT EXISTS (
            SELECT 1 FROM t_meetings
            WHERE advisor_id = %s AND completion_status = 'Scheduled'
              AND meeting_date < %s
              AND meeting_date + duration_minutes * INTERVAL '1 minute' > %s
        )
        """,(advisor_id ,end ,start ),)
    return bool (cur .fetchone ()[0 ])
def _create_event_and_meeting (cur ,creds :Credentials ,advisor_id :int ,client_id :int ,meeting_date :datetime ,duration_minutes :int ,event_body :dict ,reschedule_token_hash :str |None ,)->tuple [int ,dict ]:
    try :
        calendar =build ("calendar","v3",credentials =creds ,cache_discovery =False )
        calendar_id =_load_calendar_id (advisor_id )
        if calendar_id is None :
            calendar_id =_create_orbit_calendar (calendar ,advisor_id )
        try :
            event =_insert_event (calendar ,calendar_id ,event_body )
        except HttpError as error :
            if error .resp .status !=404 :
                raise 
            calendar_id =_create_orbit_calendar (calendar ,advisor_id )
            event =_insert_event (calendar ,calendar_id ,event_body )
    except HttpError :
        logger .exception ("Google Calendar meeting creation failed")
        raise HTTPException (status_code =502 ,detail ="Could not create Google Meet meeting.")from None 
    cur .execute ("""
            INSERT INTO t_meetings (
                advisor_id,
                client_id,
                meeting_date,
                meeting_uri,
                meeting_code,
                duration_minutes,
                google_event_id,
                reschedule_token_hash
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            RETURNING id
            """,(advisor_id ,client_id ,meeting_date ,event .get ("hangoutLink"),_meeting_code (event ),duration_minutes ,event .get ("id"),reschedule_token_hash ,),)
    meeting_id =cur .fetchone ()[0 ]
    return meeting_id ,event 
def update_calendar_event_time (advisor_id :int ,event_id :str ,new_start :datetime ,duration_minutes :int )->bool :
    """Patch the Orbit calendar event and notify its attendees."""
    calendar_id =_load_calendar_id (advisor_id )
    if not calendar_id :
        return False 
    creds =_get_valid_credentials (advisor_id )
    new_start =new_start .astimezone (UTC )
    new_end =new_start +timedelta (minutes =duration_minutes )
    calendar =build ("calendar","v3",credentials =creds ,cache_discovery =False )
    try :
        (calendar .events ().patch (calendarId =calendar_id ,eventId =event_id ,body ={"start":{"dateTime":new_start .isoformat ()},"end":{"dateTime":new_end .isoformat ()},},sendUpdates ="all",).execute ())
    except HttpError as error :
        if error .resp .status in (404 ,410 ):
            return False 
        logger .exception ("Google Calendar meeting update failed")
        raise HTTPException (status_code =502 ,detail ="Could not update Google Calendar.")from None 
    return True 
def _get_calendar_event_meeting_uri (advisor_id :int ,event_id :str )->str |None :
    calendar_id =_load_calendar_id (advisor_id )
    if not calendar_id :
        return None 
    creds =_get_valid_credentials (advisor_id )
    calendar =build ("calendar","v3",credentials =creds ,cache_discovery =False )
    try :
        event =(calendar .events ().get (calendarId =calendar_id ,eventId =event_id ).execute ())
    except HttpError as error :
        if error .resp .status in (404 ,410 ):
            return None 
        logger .exception ("Google Calendar meeting link lookup failed")
        raise HTTPException (status_code =502 ,detail ="Could not retrieve the Google Meet link.")from None 
    meeting_uri =event .get ("hangoutLink")
    if meeting_uri :
        return meeting_uri 
    return next ((entry .get ("uri")for entry in event .get ("conferenceData",{}).get ("entryPoints",[])if entry .get ("entryPointType")=="video"and entry .get ("uri")),None ,)
def _token_meeting (token :str ):
    token_hash =hashlib .sha256 (token .encode ()).hexdigest ()
    with get_connection ()as conn ,conn .cursor ()as cur :
        cur .execute ("""
            SELECT m.id, m.advisor_id, m.meeting_date, m.duration_minutes,
                   m.completion_status, m.google_event_id, a.username,
                   m.meeting_uri
            FROM t_meetings m
            JOIN t_advisors a ON a.id = m.advisor_id
            WHERE m.reschedule_token_hash = %s
            """,(token_hash ,),)
        meeting =cur .fetchone ()
    if meeting is None or str (meeting [4 ])!="Scheduled":
        raise HTTPException (status_code =404 ,detail ="Booking not found.")
    return meeting 
def _available_slot_labels (advisor_id :int ,selected_date :date ,duration_minutes :int ,exclude_meeting_id :int |None =None ,)->list [str ]:
    available =[]
    with get_connection ()as conn ,conn .cursor ()as cur :
        cur .execute ("""
            SELECT meeting_date, duration_minutes
            FROM t_meetings
            WHERE advisor_id = %s AND completion_status = 'Scheduled'
              AND (CAST(%s AS BIGINT) IS NULL OR id <> CAST(%s AS BIGINT))
              AND meeting_date < %s
              AND meeting_date + duration_minutes * INTERVAL '1 minute' > %s
            """,(advisor_id ,exclude_meeting_id ,exclude_meeting_id ,datetime .combine (selected_date +timedelta (days =1 ),time .min ,BOOKING_TIME_ZONE ).astimezone (UTC ),datetime .combine (selected_date ,time .min ,BOOKING_TIME_ZONE ).astimezone (UTC ),),)
        busy =cur .fetchall ()
    for label in BOOKING_SLOT_LABELS :
        walltime =datetime .strptime (label ,"%I:%M %p").time ()
        start =datetime .combine (selected_date ,walltime ,BOOKING_TIME_ZONE )
        end =start +timedelta (minutes =duration_minutes )
        if start <=datetime .now (BOOKING_TIME_ZONE ):
            continue 
        if not any (start .astimezone (UTC )<busy_start +timedelta (minutes =busy_duration )and end .astimezone (UTC )>busy_start for busy_start ,busy_duration in busy ):
            available .append (label )
    return available 
@public_router .get ("/availability/{advisor_id}")
def get_booking_availability (advisor_id :int ,selected_date :date ,duration_minutes :int =Query (default =45 ,ge =15 ,le =240 ),):
    return _available_slot_labels (advisor_id ,selected_date ,duration_minutes )
@public_router .get ("/manage/{token}")
def get_managed_booking (token :str ):
    meeting =_token_meeting (token )
    meeting_uri =meeting [7 ]
    if not meeting_uri and meeting [5 ]:
        meeting_uri =_get_calendar_event_meeting_uri (meeting [1 ],meeting [5 ])
        if meeting_uri :
            with get_connection ()as conn ,conn .cursor ()as cur :
                cur .execute ("UPDATE t_meetings SET meeting_uri = %s WHERE id = %s",(meeting_uri ,meeting [0 ]),)
                conn .commit ()
    return {"meeting_date":meeting [2 ],"advisor_name":meeting [6 ],"duration_minutes":meeting [3 ],"meeting_uri":meeting_uri ,}
@public_router .get ("/manage/{token}/availability")
def get_managed_booking_availability (token :str ,selected_date :date ):
    meeting =_token_meeting (token )
    return _available_slot_labels (meeting [1 ],selected_date ,meeting [3 ])
@public_router .post ("/manage/{token}/reschedule")
def reschedule_managed_booking (token :str ,payload :PublicRescheduleRequest ):
    token_hash =hashlib .sha256 (token .encode ()).hexdigest ()
    new_start =payload .new_start .astimezone (UTC )
    with get_connection ()as conn ,conn .cursor ()as cur :
        cur .execute ("SELECT advisor_id FROM t_meetings WHERE reschedule_token_hash = %s",(token_hash ,),)
        owner =cur .fetchone ()
        if owner is None :
            raise HTTPException (status_code =404 ,detail ="Booking not found.")
        advisor_id =owner [0 ]
        cur .execute ("SELECT pg_advisory_xact_lock(%s, %s)",(26 ,advisor_id ))
        cur .execute ("""SELECT m.id, m.advisor_id, m.meeting_date, m.duration_minutes,
                      m.completion_status, m.google_event_id, m.meeting_uri
               FROM t_meetings m WHERE m.reschedule_token_hash = %s FOR UPDATE""",(token_hash ,),)
        meeting =cur .fetchone ()
        if meeting is None or str (meeting [4 ])!="Scheduled":
            raise HTTPException (status_code =404 ,detail ="Booking not found.")
        (meeting_id ,advisor_id ,current_start ,duration_minutes ,_ ,event_id ,meeting_uri ,)=meeting 
        if current_start <=datetime .now (UTC ):
            raise HTTPException (status_code =409 ,detail ="Past meetings cannot be rescheduled.")
        if new_start <=datetime .now (UTC ):
            raise HTTPException (status_code =422 ,detail ="Meeting must be in the future.")
        local_start =new_start .astimezone (BOOKING_TIME_ZONE )
        label =local_start .strftime ("%I:%M %p")
        if (label not in BOOKING_SLOT_LABELS or local_start .second or local_start .microsecond ):
            raise HTTPException (status_code =409 ,detail ="Time slot is unavailable.")
        if label not in _available_slot_labels (advisor_id ,local_start .date (),duration_minutes ,meeting_id ):
            raise HTTPException (status_code =409 ,detail ="Time slot is unavailable.")
        if event_id and not meeting_uri :
            meeting_uri =_get_calendar_event_meeting_uri (advisor_id ,event_id )
        calendar_updated =False 
        if event_id :
            calendar_updated =update_calendar_event_time (advisor_id ,event_id ,new_start ,duration_minutes )
            if not meeting_uri :
                meeting_uri =_get_calendar_event_meeting_uri (advisor_id ,event_id )
        cur .execute ("""UPDATE t_meetings
               SET meeting_date = %s, meeting_uri = COALESCE(meeting_uri, %s),
                   updated_at = NOW()
               WHERE id = %s""",(new_start ,meeting_uri ,meeting_id ),)
    manage_url =f"{settings .FRONTEND_URL .rstrip ('/')}/manage-booking/{token }"
    notify_client_rescheduled (meeting_id ,new_start ,meeting_uri ,manage_url )
    notify_advisor_rescheduled (meeting_id ,new_start ,meeting_uri )
    return {"meeting_date":new_start ,"meeting_uri":meeting_uri ,"notification_status":"calendar_updated"if calendar_updated else "no_calendar_event",}
def _insert_event (calendar ,calendar_id :str ,event_body :dict )->dict :
    return (calendar .events ().insert (calendarId =calendar_id ,body =event_body ,conferenceDataVersion =1 ,sendUpdates ="all",).execute ())
def _create_orbit_calendar (calendar ,advisor_id :int )->str :
    created =(calendar .calendars ().insert (body ={"summary":ORBIT_CALENDAR_NAME }).execute ())
    with get_connection ()as conn ,conn .cursor ()as cur :
        cur .execute ("UPDATE google_oauth_credentials SET calendar_id = %s WHERE advisor_id = %s",(created ["id"],advisor_id ),)
        conn .commit ()
    return created ["id"]
def _load_calendar_id (advisor_id :int )->str |None :
    with get_connection ()as conn ,conn .cursor ()as cur :
        cur .execute ("SELECT calendar_id FROM google_oauth_credentials WHERE advisor_id = %s",(advisor_id ,),)
        row =cur .fetchone ()
    return row [0 ]if row else None 
def _get_valid_credentials (advisor_id :int )->Credentials :
    creds =_load_credentials (advisor_id )
    if creds is None :
        raise HTTPException (status_code =409 ,detail ="Google account not connected.")
    if not creds .valid :
        try :
            creds .refresh (GoogleRequest ())
        except RefreshError :
            raise HTTPException (status_code =409 ,detail ="Google account must be reconnected.")from None 
        _save_credentials (advisor_id ,creds )
    return creds 
def _build_flow (state :str |None =None ,code_verifier :str |None =None )->Flow :
    try :
        flow =Flow .from_client_secrets_file (settings .GOOGLE_CLIENT_SECRETS_FILE ,scopes =SCOPES ,state =state ,code_verifier =code_verifier or None ,autogenerate_code_verifier =code_verifier is None ,)
    except FileNotFoundError :
        raise HTTPException (status_code =503 ,detail ="Google integration is not configured.")from None 
    flow .redirect_uri =(f"{settings .api_url (APIVersion .V1 )}{router .url_path_for ('oauth2callback')}")
    return flow 
def _load_credentials (advisor_id :int )->Credentials |None :
    with get_connection ()as conn ,conn .cursor ()as cur :
        cur .execute ("SELECT credentials FROM google_oauth_credentials WHERE advisor_id = %s",(advisor_id ,),)
        row =cur .fetchone ()
    if row is None :
        return None 
    try :
        info =json .loads (decrypt_token (row [0 ]))
    except InvalidToken :
        logger .warning ("Stored Google credentials could not be decrypted")
        return None 
    return Credentials .from_authorized_user_info (info ,SCOPES )
def _save_credentials (advisor_id :int ,creds :Credentials )->None :
    with get_connection ()as conn ,conn .cursor ()as cur :
        cur .execute ("""
                INSERT INTO google_oauth_credentials (advisor_id, credentials)
                VALUES (%s, %s)
                ON CONFLICT (advisor_id) DO UPDATE
                SET credentials = EXCLUDED.credentials, updated_at = NOW()
                """,(advisor_id ,encrypt_token (creds .to_json ())),)
        conn .commit ()

# === /home/lugia/code/soen490/real-book/backend/app/api/v2/routers/availability.py ===
"""Routes for advisors to set when they can be booked.

Schemes are stored in the existing availability tables:
- the default scheme is availability_rules rows with no valid_until,
- a month or week scheme is availability_rules rows dated to that period,
- a single day (custom hours, a day off, vacation or one-off breaks) is
  availability_overrides rows.

rules_for_date() in app/services/availability.py decides which one applies:
day > week > month > default.
"""
from __future__ import annotations 
import calendar 
from datetime import UTC ,date ,datetime ,time ,timedelta 
from itertools import pairwise 
from typing import Annotated ,Any ,Literal 
from uuid import UUID 
from zoneinfo import ZoneInfo 
from fastapi import APIRouter ,Depends ,HTTPException ,Query ,Response ,status 
from pydantic import BaseModel ,Field ,field_validator ,model_validator 
from sqlalchemy import bindparam ,text 
from sqlalchemy .dialects .postgresql import TSTZRANGE 
from sqlalchemy .ext .asyncio import AsyncSession 
from app .api .v2 .schemas .base import RequestSchema ,validate_iana_timezone 
from app .dependencies .advisor import get_current_membership 
from app .dependencies .uow import get_clock ,get_uow 
from app .domain .entities import AvailabilityOverride ,AvailabilityRule 
from app .domain .structs import TimeWindow 
from app .domain .uow import AbstractUnitOfWork 
from app .infrastructure .repositories .helpers import _to_pg_tstzrange 
from app .services .availability import AvailabilityDomainService ,rules_for_date 
router =APIRouter (prefix ="/availability",tags =["Availability"])
DEFAULT_TIMEZONE ="America/New_York"
DEFAULT_SCHEME_FROM =date (1970 ,1 ,1 )
VACATION ="vacation"
BREAK ="break"
MAX_RANGE_DAYS =93 
Weekday =Literal ["sunday","monday","tuesday","wednesday","thursday","friday","saturday"]
WEEKDAYS :tuple [Weekday ,...]=("sunday","monday","tuesday","wednesday","thursday","friday","saturday",)
Advisor =Annotated [dict [str ,Any ],Depends (get_current_membership )]
UnitOfWork =Annotated [AbstractUnitOfWork ,Depends (get_uow )]
Today =Annotated [datetime ,Depends (get_clock )]
class TimeRange (RequestSchema ):
    start_time :time 
    end_time :time 
    @model_validator (mode ="after")
    def check_order (self )->TimeRange :
        if self .end_time <=self .start_time :
            raise ValueError ("end_time must be after start_time.")
        return self 
class SchemeBlock (TimeRange ):
    days :list [Weekday ]=Field (min_length =1 )
class Scheme (RequestSchema ):
    """Weekly hours, e.g. weekdays 9-12 and 13-17."""
    timezone :str =DEFAULT_TIMEZONE 
    blocks :list [SchemeBlock ]=Field (min_length =1 )
    _check_timezone =field_validator ("timezone")(validate_iana_timezone )
    @model_validator (mode ="after")
    def check_no_overlap (self )->Scheme :
        for day in WEEKDAYS :
            _check_no_overlap ([b for b in self .blocks if day in b .days ])
        return self 
class DaySchedule (RequestSchema ):
    """Hours for one date. No windows means the day off."""
    timezone :str =DEFAULT_TIMEZONE 
    windows :list [TimeRange ]=Field (default_factory =list )
    _check_timezone =field_validator ("timezone")(validate_iana_timezone )
    @model_validator (mode ="after")
    def check_no_overlap (self )->DaySchedule :
        _check_no_overlap (self .windows )
        return self 
class Breaks (DaySchedule ):
    """One-off breaks taken out of a day's hours, e.g. a 14:00-14:30 appointment."""
    windows :list [TimeRange ]=Field (min_length =1 )
class Preset (RequestSchema ):
    """A pre-made scheme. Vacation means no availability."""
    preset :Literal ["vacation"]
GroupType =Literal ["default","normal","vacation"]
class AvailabilityGroup (BaseModel ):
    type :GroupType 
    availability :list [list [float ]]
    dates :list [date ]
def _check_no_overlap (ranges :list [Any ])->None :
    ordered =sorted (ranges ,key =lambda r :r .start_time )
    for earlier ,later in pairwise (ordered ):
        if later .start_time <earlier .end_time :
            raise ValueError ("Time ranges on the same day must not overlap.")
@router .get ("/default",response_model =Scheme )
async def get_default_scheme (advisor :Advisor ,uow :UnitOfWork )->Scheme :
    async with uow :
        await uow .set_tenant_context (advisor ["organization_id"])
        rules =await uow .schedules .get_advisor_rules (advisor ["organization_id"],advisor ["membership_id"])
    default_rules =[r for r in rules if r .valid_until is None ]
    if not default_rules :
        raise HTTPException (status_code =404 ,detail ="No default scheme is set.")
    return _rules_to_scheme (default_rules )
@router .put ("/default",status_code =status .HTTP_204_NO_CONTENT )
async def set_default_scheme (scheme :Scheme ,advisor :Advisor ,uow :UnitOfWork )->Response :
    async with uow :
        await uow .set_tenant_context (advisor ["organization_id"])
        await _replace_rules (uow ,advisor ,None ,scheme )
        await uow .commit ()
    return Response (status_code =status .HTTP_204_NO_CONTENT )
@router .put ("/months/{month}",status_code =status .HTTP_204_NO_CONTENT )
async def set_month_scheme (month :str ,body :Scheme |Preset ,advisor :Advisor ,uow :UnitOfWork ,now :Today )->Response :
    start ,end =_month_range (month )
    await _set_period (uow ,advisor ,start ,end ,body ,now .date ())
    return Response (status_code =status .HTTP_204_NO_CONTENT )
@router .delete ("/months/{month}",status_code =status .HTTP_204_NO_CONTENT )
async def clear_month_scheme (month :str ,advisor :Advisor ,uow :UnitOfWork )->Response :
    start ,end =_month_range (month )
    await _clear_period (uow ,advisor ,start ,end )
    return Response (status_code =status .HTTP_204_NO_CONTENT )
@router .put ("/weeks/{week}",status_code =status .HTTP_204_NO_CONTENT )
async def set_week_scheme (week :date ,body :Scheme |Preset ,advisor :Advisor ,uow :UnitOfWork ,now :Today )->Response :
    start ,end =_week_range (week )
    await _set_period (uow ,advisor ,start ,end ,body ,now .date ())
    return Response (status_code =status .HTTP_204_NO_CONTENT )
@router .delete ("/weeks/{week}",status_code =status .HTTP_204_NO_CONTENT )
async def clear_week_scheme (week :date ,advisor :Advisor ,uow :UnitOfWork )->Response :
    start ,end =_week_range (week )
    await _clear_period (uow ,advisor ,start ,end )
    return Response (status_code =status .HTTP_204_NO_CONTENT )
@router .put ("/days/{day}",status_code =status .HTTP_204_NO_CONTENT )
async def set_day_schedule (day :date ,body :DaySchedule |Preset ,advisor :Advisor ,uow :UnitOfWork ,now :Today ,)->Response :
    _reject_past (day ,now .date ())
    async with uow :
        await uow .set_tenant_context (advisor ["organization_id"])
        await _delete_day_overrides (uow ,advisor ,day )
        if isinstance (body ,Preset )or not body .windows :
            await _insert_day_off (uow ,advisor ,[day ],VACATION )
        else :
            await _insert_day_windows (uow ,advisor ,day ,body )
        await uow .commit ()
    return Response (status_code =status .HTTP_204_NO_CONTENT )
@router .delete ("/days/{day}",status_code =status .HTTP_204_NO_CONTENT )
async def clear_day_schedule (day :date ,advisor :Advisor ,uow :UnitOfWork )->Response :
    async with uow :
        await uow .set_tenant_context (advisor ["organization_id"])
        await _delete_day_overrides (uow ,advisor ,day )
        await uow .commit ()
    return Response (status_code =status .HTTP_204_NO_CONTENT )
@router .post ("/days/{day}/breaks",status_code =status .HTTP_204_NO_CONTENT )
async def add_day_breaks (day :date ,body :Breaks ,advisor :Advisor ,uow :UnitOfWork ,now :Today )->Response :
    """Block times on one date, keeping the rest of that day's hours."""
    _reject_past (day ,now .date ())
    async with uow :
        await uow .set_tenant_context (advisor ["organization_id"])
        await _insert_day_windows (uow ,advisor ,day ,body ,is_available =False ,reason =BREAK )
        await uow .commit ()
    return Response (status_code =status .HTTP_204_NO_CONTENT )
@router .delete ("/days/{day}/breaks",status_code =status .HTTP_204_NO_CONTENT )
async def clear_day_breaks (day :date ,advisor :Advisor ,uow :UnitOfWork )->Response :
    """Remove that date's breaks; any custom hours or day off stay."""
    async with uow :
        await uow .set_tenant_context (advisor ["organization_id"])
        await _delete_day_overrides (uow ,advisor ,day ,reason =BREAK )
        await uow .commit ()
    return Response (status_code =status .HTTP_204_NO_CONTENT )
@router .get ("",response_model =list [AvailabilityGroup ])
async def get_availability (start :Annotated [date ,Query ()],end :Annotated [date ,Query ()],advisor :Advisor ,uow :UnitOfWork ,now :Today ,)->list [AvailabilityGroup ]:
    if end <start or (end -start ).days >=MAX_RANGE_DAYS :
        raise HTTPException (status_code =422 ,detail =f"end must be on or after start, within {MAX_RANGE_DAYS } days.",)
    search_window =TimeWindow (datetime .combine (start -timedelta (days =1 ),time .min ,tzinfo =UTC ),datetime .combine (end +timedelta (days =2 ),time .min ,tzinfo =UTC ),)
    async with uow :
        await uow .set_tenant_context (advisor ["organization_id"])
        rules ,overrides =await _load (uow ,advisor ,start ,end )
        busy =await uow .schedules .get_opaque_busy_windows (advisor ["organization_id"],advisor ["membership_id"],search_window ,now )
    return group_availability (rules ,overrides ,start ,end ,busy )
def group_availability (rules :list [AvailabilityRule ],overrides :list [AvailabilityOverride ],start :date ,end :date ,busy :list [TimeWindow ]|None =None ,)->list [AvailabilityGroup ]:
    """Each date's free hours (minus busy time), grouped by type and hours."""
    default_rules =[r for r in rules if r .valid_until is None ]
    fallback_tz =default_rules [0 ].timezone if default_rules else DEFAULT_TIMEZONE 
    groups :dict [tuple [GroupType ,tuple [tuple [float ,float ],...]],list [date ]]={}
    day =start 
    while day <=end :
        todays_overrides =[o for o in overrides if o .override_date ==day ]
        todays_rules ,is_default =rules_for_date (rules ,day )
        tz =ZoneInfo (todays_rules [0 ].timezone if todays_rules else fallback_tz )
        kind :GroupType 
        if any (not o .is_available and o .custom_window is None for o in todays_overrides ):
            kind ="vacation"
        elif todays_overrides or not is_default :
            kind ="normal"
        else :
            kind ="default"
        windows =AvailabilityDomainService .resolve_working_windows (rules =rules ,overrides =overrides ,start_date =day ,end_date =day )
        windows =[free for w in windows for free in w .subtract_many (busy or [])]
        hours =tuple ((_local_hours (w .start_at ,tz ,day ),_local_hours (w .end_at ,tz ,day ))for w in sorted (windows ,key =lambda w :w .start_at ))
        groups .setdefault ((kind ,hours ),[]).append (day )
        day +=timedelta (days =1 )
    result =[AvailabilityGroup (type =kind ,availability =[list (pair )for pair in hours ],dates =dates ,)for (kind ,hours ),dates in groups .items ()]
    return sorted (result ,key =lambda g :g .type !="default")
def _local_hours (instant :datetime ,tz :ZoneInfo ,day :date )->float :
    local =instant .astimezone (tz )
    hours =local .hour +local .minute /60 
    if local .date ()>day :
        hours +=24 
    return round (hours ,2 )
def _month_range (month :str )->tuple [date ,date ]:
    try :
        first =datetime .strptime (month ,"%Y-%m").date ()
    except ValueError :
        raise HTTPException (status_code =422 ,detail ="month must look like YYYY-MM.")from None 
    last_day =calendar .monthrange (first .year ,first .month )[1 ]
    return first ,first .replace (day =last_day )
def _week_range (day :date )->tuple [date ,date ]:
    monday =day -timedelta (days =day .weekday ())
    return monday ,monday +timedelta (days =6 )
def _reject_past (end :date ,today :date )->None :
    if end <today :
        raise HTTPException (status_code =422 ,detail ="That period has already ended.")
def _period_reason (start :date ,end :date )->str :
    return f"{VACATION }:{start .isoformat ()}:{end .isoformat ()}"
async def _set_period (uow :AbstractUnitOfWork ,advisor :dict [str ,Any ],start :date ,end :date ,body :Scheme |Preset ,today :date ,)->None :
    _reject_past (end ,today )
    async with uow :
        await uow .set_tenant_context (advisor ["organization_id"])
        await _delete_period (uow ,advisor ,start ,end )
        if isinstance (body ,Preset ):
            days =[start +timedelta (days =i )for i in range ((end -start ).days +1 )]
            await _insert_day_off (uow ,advisor ,days ,_period_reason (start ,end ))
        else :
            await _replace_rules (uow ,advisor ,(start ,end ),body )
        await uow .commit ()
async def _clear_period (uow :AbstractUnitOfWork ,advisor :dict [str ,Any ],start :date ,end :date )->None :
    async with uow :
        await uow .set_tenant_context (advisor ["organization_id"])
        await _delete_period (uow ,advisor ,start ,end )
        await uow .commit ()
def _session (uow :AbstractUnitOfWork )->AsyncSession :
    session =getattr (uow ,"_session",None )
    if session is None :
        raise RuntimeError ("UnitOfWork session is not active.")
    return session 
def _ids (advisor :dict [str ,Any ])->dict [str ,UUID ]:
    return {"org_id":advisor ["organization_id"],"adv_id":advisor ["membership_id"]}
async def _load (uow :AbstractUnitOfWork ,advisor :dict [str ,Any ],start :date ,end :date )->tuple [list [AvailabilityRule ],list [AvailabilityOverride ]]:
    org_id ,adv_id =advisor ["organization_id"],advisor ["membership_id"]
    rules =await uow .schedules .get_advisor_rules (org_id ,adv_id )
    overrides =await uow .schedules .get_advisor_overrides (org_id ,adv_id ,start ,end )
    return rules ,overrides 
def _rules_to_scheme (rules :list [AvailabilityRule ])->Scheme :
    blocks :dict [tuple [time ,time ],list [Weekday ]]={}
    for rule in sorted (rules ,key =lambda r :(r .start_time ,r .day_of_week )):
        blocks .setdefault ((rule .start_time ,rule .end_time ),[]).append (WEEKDAYS [rule .day_of_week ])
    return Scheme (timezone =rules [0 ].timezone ,blocks =[SchemeBlock (days =days ,start_time =start ,end_time =end )for (start ,end ),days in blocks .items ()],)
async def _replace_rules (uow :AbstractUnitOfWork ,advisor :dict [str ,Any ],period :tuple [date ,date ]|None ,scheme :Scheme ,)->None :
    """Replace the default scheme (period=None) or one period's scheme."""
    session =_session (uow )
    if period is None :
        await session .execute (text ("DELETE FROM availability_rules WHERE organization_id = :org_id "  "AND advisor_membership_id = :adv_id AND valid_until IS NULL"),_ids (advisor ),)
    valid_from ,valid_until =period or (DEFAULT_SCHEME_FROM ,None )
    await session .execute (text ("""
            INSERT INTO availability_rules (
                organization_id, advisor_membership_id, day_of_week,
                start_time, end_time, timezone, valid_from, valid_until
            ) VALUES (
                :org_id, :adv_id, :day_of_week,
                :start_time, :end_time, :timezone, :valid_from, :valid_until
            )
            """),[{**_ids (advisor ),"day_of_week":WEEKDAYS .index (day ),"start_time":block .start_time ,"end_time":block .end_time ,"timezone":scheme .timezone ,"valid_from":valid_from ,"valid_until":valid_until ,}for block in scheme .blocks for day in block .days ],)
async def _delete_period (uow :AbstractUnitOfWork ,advisor :dict [str ,Any ],start :date ,end :date )->None :
    session =_session (uow )
    params ={**_ids (advisor ),"start":start ,"end":end }
    await session .execute (text ("DELETE FROM availability_rules WHERE organization_id = :org_id "  "AND advisor_membership_id = :adv_id "  "AND valid_from = :start AND valid_until = :end"),params ,)
    await session .execute (text ("DELETE FROM availability_overrides WHERE organization_id = :org_id "  "AND advisor_membership_id = :adv_id AND reason = :reason"),{**_ids (advisor ),"reason":_period_reason (start ,end )},)
async def _delete_day_overrides (uow :AbstractUnitOfWork ,advisor :dict [str ,Any ],day :date ,reason :str |None =None ,)->None :
    """Delete the date's overrides, or only those with the given reason."""
    await _session (uow ).execute (text ("DELETE FROM availability_overrides WHERE organization_id = :org_id "  "AND advisor_membership_id = :adv_id AND override_date = :day "  "AND (CAST(:reason AS text) IS NULL OR reason = :reason)"),{**_ids (advisor ),"day":day ,"reason":reason },)
async def _insert_day_off (uow :AbstractUnitOfWork ,advisor :dict [str ,Any ],days :list [date ],reason :str )->None :
    await _session (uow ).execute (text ("""
            INSERT INTO availability_overrides (
                organization_id, advisor_membership_id, override_date,
                is_available, reason
            ) VALUES (:org_id, :adv_id, :day, FALSE, :reason)
            """),[{**_ids (advisor ),"day":day ,"reason":reason }for day in days ],)
async def _insert_day_windows (uow :AbstractUnitOfWork ,advisor :dict [str ,Any ],day :date ,body :DaySchedule ,*,is_available :bool =True ,reason :str |None =None ,)->None :
    """Insert custom hours (is_available) or breaks (not is_available) for a date."""
    tz =ZoneInfo (body .timezone )
    await _session (uow ).execute (text ("""
            INSERT INTO availability_overrides (
                organization_id, advisor_membership_id, override_date,
                is_available, custom_window, reason
            ) VALUES (:org_id, :adv_id, :day, :is_available, :window, :reason)
            """).bindparams (bindparam ("window",type_ =TSTZRANGE )),[{**_ids (advisor ),"day":day ,"is_available":is_available ,"reason":reason ,"window":_to_pg_tstzrange (TimeWindow (datetime .combine (day ,w .start_time ,tzinfo =tz ),datetime .combine (day ,w .end_time ,tzinfo =tz ),)),}for w in body .windows ],)

# === /home/lugia/code/soen490/real-book/backend/app/api/v2/routers/google_meet_integration.py ===
"""Google Meet spaces, scheduled Meet meetings and public bookings.

The advisor's Google account is connected through google_oauth.py; this module
uses the stored credentials from there.
"""
import hashlib 
import secrets 
import uuid 
from datetime import UTC ,date ,datetime ,time ,timedelta 
from typing import Any 
from zoneinfo import ZoneInfo 
from fastapi import APIRouter ,Depends ,HTTPException ,Query 
from google .api_core .exceptions import GoogleAPICallError 
from google .apps import meet_v2 
from google .oauth2 .credentials import Credentials 
from googleapiclient .discovery import build 
from googleapiclient .errors import HttpError 
from psycopg .errors import UniqueViolation 
from pydantic import AwareDatetime ,BaseModel ,EmailStr ,Field 
from app .api .v2 .routers .google_oauth import get_valid_credentials 
from app .auth import get_current_advisor 
from app .core .config import settings 
from app .dependencies .advisor import LEGACY_ADVISOR_ISSUER 
from app .dependencies .db import get_connection 
from app .domain .entities import AvailabilityOverride ,AvailabilityRule 
from app .domain .structs import TimeWindow 
from app .observability .logging_config import get_logger 
from app .services .availability import AvailabilityDomainService 
from app .services .booking_emails import (notify_advisor_booking ,notify_advisor_rescheduled ,notify_client_rescheduled ,send_booking_confirmation ,)
logger =get_logger ("google_meet_integration")
ORBIT_CALENDAR_NAME ="Orbit Meetings"
router =APIRouter (prefix ="/google-meet-integration",tags =["Google Meet Integration"],dependencies =[Depends (get_current_advisor )],)
public_router =APIRouter (prefix ="/google-meet-integration",tags =["Google Meet Integration"],)
class MeetingCreate (BaseModel ):
    client_id :int =Field (gt =0 )
    title :str =Field (default ="Meeting",min_length =1 ,max_length =200 )
    start :AwareDatetime 
    duration_minutes :int =Field (default =60 ,ge =1 ,le =24 *60 )
class BookingCreate (BaseModel ):
    email :EmailStr 
    name :str =Field (min_length =1 ,max_length =200 )
    phone_number :str =Field (min_length =1 ,max_length =32 )
    title :str =Field (default ="Meeting",min_length =1 ,max_length =200 )
    start :AwareDatetime 
    duration_minutes :int =Field (default =60 ,ge =1 ,le =24 *60 )
    notes :str |None =Field (default =None ,max_length =2000 )
class PublicRescheduleRequest (BaseModel ):
    new_start :AwareDatetime 
BOOKING_TIME_ZONE =ZoneInfo ("America/New_York")
SLOT_STEP_MINUTES =30 
_NO_ID =uuid .UUID (int =0 )
FALLBACK_RULES =[AvailabilityRule (id =_NO_ID ,organization_id =_NO_ID ,advisor_membership_id =_NO_ID ,day_of_week =day ,start_time =start ,end_time =end ,timezone ="America/New_York",valid_from =date (1970 ,1 ,1 ),)for day in range (1 ,6 )for start ,end in ((time (9 ),time (12 )),(time (12 ,30 ),time (17 )))]
@router .post ("/spaces",status_code =201 )
def create_space (advisor :dict [str ,int ]=Depends (get_current_advisor )):
    creds =get_valid_credentials (advisor ["id"])
    try :
        client =meet_v2 .SpacesServiceClient (credentials =creds )
        space =client .create_space (request =meet_v2 .CreateSpaceRequest ())
    except GoogleAPICallError :
        logger .exception ("Google Meet space creation failed")
        raise HTTPException (status_code =502 ,detail ="Could not create Google Meet space.")from None 
    return {"name":space .name ,"meeting_uri":space .meeting_uri ,"meeting_code":space .meeting_code ,}
@router .post ("/meetings",status_code =201 )
def create_meeting (meeting :MeetingCreate ,advisor :dict [str ,int ]=Depends (get_current_advisor )):
    creds =get_valid_credentials (advisor ["id"])
    event_body =_build_event_body (meeting .title ,meeting .start ,meeting .duration_minutes )
    meeting_id ,event =_schedule_calendar_event (creds ,advisor ["id"],meeting .client_id ,meeting .start ,meeting .duration_minutes ,event_body ,)
    return {"meeting_id":meeting_id ,"client_id":meeting .client_id ,"event_id":event ["id"],"title":event .get ("summary"),"start":event ["start"]["dateTime"],"end":event ["end"]["dateTime"],"meeting_uri":event .get ("hangoutLink"),"meeting_code":_meeting_code (event ),"calendar_link":event .get ("htmlLink"),}
@public_router .get ("/advisors")
def list_bookable_advisors ():
    with get_connection ()as conn ,conn .cursor ()as cur :
        cur .execute ("""
                SELECT a.id, a.username
                FROM t_advisors a
                JOIN google_oauth_credentials g ON g.advisor_id = a.id
                ORDER BY a.username, a.id
                """)
        rows =cur .fetchall ()
    return [{"id":row [0 ],"username":row [1 ]}for row in rows ]
@public_router .post ("/book/{advisor_id}",status_code =201 )
def book_meeting (advisor_id :int ,booking :BookingCreate ):
    if booking .start <=datetime .now (UTC ):
        raise HTTPException (status_code =422 ,detail ="Meeting must be in the future.")
    try :
        creds =get_valid_credentials (advisor_id )
    except HTTPException :
        raise HTTPException (status_code =404 ,detail ="Advisor is not accepting bookings.")from None 
    _require_bookable_slot (advisor_id ,booking .start ,booking .duration_minutes )
    client_id =_get_or_create_booking_client (advisor_id ,booking )
    raw_token =secrets .token_urlsafe (32 )
    token_hash =hashlib .sha256 (raw_token .encode ()).hexdigest ()
    manage_url =f"{settings .FRONTEND_URL .rstrip ('/')}/manage-booking/{raw_token }"
    description ="\n\nManage or reschedule this meeting: "+manage_url 
    if booking .notes :
        description =booking .notes +description 
    event_body =_build_event_body (booking .title ,booking .start ,booking .duration_minutes ,attendees =[{"email":booking .email ,"displayName":booking .name }],description =description ,)
    meeting_id ,event =_schedule_calendar_event (creds ,advisor_id ,client_id ,booking .start ,booking .duration_minutes ,event_body ,token_hash ,)
    meeting_uri =event .get ("hangoutLink")
    if not meeting_uri and event .get ("id"):
        meeting_uri =_get_calendar_event_meeting_uri (advisor_id ,event ["id"])
        if meeting_uri :
            with get_connection ()as conn ,conn .cursor ()as cur :
                cur .execute ("UPDATE t_meetings SET meeting_uri = %s WHERE id = %s",(meeting_uri ,meeting_id ),)
                conn .commit ()
    send_booking_confirmation (booking .email ,booking .name ,booking .start ,meeting_uri ,manage_url ,)
    notify_advisor_booking (meeting_id ,booking .start ,meeting_uri )
    return {"meeting_id":meeting_id ,"title":event .get ("summary"),"start":event ["start"]["dateTime"],"end":event ["end"]["dateTime"],"meeting_uri":meeting_uri ,"meeting_code":_meeting_code (event ),"reschedule_token":raw_token ,}
def _get_or_create_booking_client (advisor_id :int ,booking :BookingCreate )->int :
    with get_connection ()as conn ,conn .cursor ()as cur :
        cur .execute ("SELECT id, advisor_id FROM t_clients WHERE lower(email) = lower(%s)",(booking .email ,),)
        row =cur .fetchone ()
        if row is not None :
            if row [1 ]!=advisor_id :
                raise HTTPException (status_code =409 ,detail ="This email can't be used to book with this advisor.",)
            return row [0 ]
        try :
            cur .execute ("""
                    INSERT INTO t_clients (name, email, phone_number, advisor_id)
                    VALUES (%s, %s, %s, %s)
                    RETURNING id
                    """,(booking .name ,booking .email ,booking .phone_number ,advisor_id ),)
        except UniqueViolation :
            raise HTTPException (status_code =409 ,detail ="This phone number can't be used to book with this advisor.",)from None 
        client_id =cur .fetchone ()[0 ]
        conn .commit ()
    return client_id 
def _build_event_body (title :str ,start :datetime ,duration_minutes :int ,attendees :list [dict ]|None =None ,description :str |None =None ,)->dict :
    end =start +timedelta (minutes =duration_minutes )
    event_body :dict [str ,Any ]={"summary":title ,"start":{"dateTime":start .isoformat ()},"end":{"dateTime":end .isoformat ()},"conferenceData":{"createRequest":{"requestId":str (uuid .uuid4 ()),"conferenceSolutionKey":{"type":"hangoutsMeet"},}},}
    if attendees :
        event_body ["attendees"]=attendees 
    if description :
        event_body ["description"]=description 
    return event_body 
def _meeting_code (event :dict )->str |None :
    return event .get ("conferenceData",{}).get ("conferenceId")
def _schedule_calendar_event (creds :Credentials ,advisor_id :int ,client_id :int ,meeting_date :datetime ,duration_minutes :int ,event_body :dict ,reschedule_token_hash :str |None =None ,)->tuple [int ,dict ]:
    with get_connection ()as conn ,conn .cursor ()as cur :
        cur .execute ("SELECT 1 FROM t_clients WHERE id = %s AND advisor_id = %s",(client_id ,advisor_id ),)
        if cur .fetchone ()is None :
            raise HTTPException (status_code =404 ,detail ="Client not found.")
        cur .execute ("SELECT pg_advisory_xact_lock(%s, %s)",(26 ,advisor_id ))
        meeting_end =meeting_date +timedelta (minutes =duration_minutes )
        if _overlaps_scheduled_meeting (cur ,advisor_id ,meeting_date ,meeting_end ):
            raise HTTPException (status_code =409 ,detail ="Time slot is unavailable.")
        meeting_id ,event =_create_event_and_meeting (cur ,creds ,advisor_id ,client_id ,meeting_date ,duration_minutes ,event_body ,reschedule_token_hash ,)
        conn .commit ()
    return meeting_id ,event 
def _overlaps_scheduled_meeting (cur ,advisor_id :int ,start :datetime ,end :datetime )->bool :
    """Whether the advisor has a scheduled meeting overlapping [start, end)."""
    cur .execute ("""
        SELECT EXISTS (
            SELECT 1 FROM t_meetings
            WHERE advisor_id = %s AND completion_status = 'Scheduled'
              AND meeting_date < %s
              AND meeting_date + duration_minutes * INTERVAL '1 minute' > %s
        )
        """,(advisor_id ,end ,start ),)
    return bool (cur .fetchone ()[0 ])
def _create_event_and_meeting (cur ,creds :Credentials ,advisor_id :int ,client_id :int ,meeting_date :datetime ,duration_minutes :int ,event_body :dict ,reschedule_token_hash :str |None ,)->tuple [int ,dict ]:
    try :
        calendar =build ("calendar","v3",credentials =creds ,cache_discovery =False )
        calendar_id =_load_calendar_id (advisor_id )
        if calendar_id is None :
            calendar_id =_create_orbit_calendar (calendar ,advisor_id )
        try :
            event =_insert_event (calendar ,calendar_id ,event_body )
        except HttpError as error :
            if error .resp .status !=404 :
                raise 
            calendar_id =_create_orbit_calendar (calendar ,advisor_id )
            event =_insert_event (calendar ,calendar_id ,event_body )
    except HttpError :
        logger .exception ("Google Calendar meeting creation failed")
        raise HTTPException (status_code =502 ,detail ="Could not create Google Meet meeting.")from None 
    cur .execute ("""
            INSERT INTO t_meetings (
                advisor_id,
                client_id,
                meeting_date,
                meeting_uri,
                meeting_code,
                duration_minutes,
                google_event_id,
                reschedule_token_hash
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            RETURNING id
            """,(advisor_id ,client_id ,meeting_date ,event .get ("hangoutLink"),_meeting_code (event ),duration_minutes ,event .get ("id"),reschedule_token_hash ,),)
    meeting_id =cur .fetchone ()[0 ]
    return meeting_id ,event 
def update_calendar_event_time (advisor_id :int ,event_id :str ,new_start :datetime ,duration_minutes :int )->bool :
    """Patch the Orbit calendar event and notify its attendees."""
    calendar_id =_load_calendar_id (advisor_id )
    if not calendar_id :
        return False 
    creds =get_valid_credentials (advisor_id )
    new_start =new_start .astimezone (UTC )
    new_end =new_start +timedelta (minutes =duration_minutes )
    calendar =build ("calendar","v3",credentials =creds ,cache_discovery =False )
    try :
        (calendar .events ().patch (calendarId =calendar_id ,eventId =event_id ,body ={"start":{"dateTime":new_start .isoformat ()},"end":{"dateTime":new_end .isoformat ()},},sendUpdates ="all",).execute ())
    except HttpError as error :
        if error .resp .status in (404 ,410 ):
            return False 
        logger .exception ("Google Calendar meeting update failed")
        raise HTTPException (status_code =502 ,detail ="Could not update Google Calendar.")from None 
    return True 
def _get_calendar_event_meeting_uri (advisor_id :int ,event_id :str )->str |None :
    calendar_id =_load_calendar_id (advisor_id )
    if not calendar_id :
        return None 
    creds =get_valid_credentials (advisor_id )
    calendar =build ("calendar","v3",credentials =creds ,cache_discovery =False )
    try :
        event =(calendar .events ().get (calendarId =calendar_id ,eventId =event_id ).execute ())
    except HttpError as error :
        if error .resp .status in (404 ,410 ):
            return None 
        logger .exception ("Google Calendar meeting link lookup failed")
        raise HTTPException (status_code =502 ,detail ="Could not retrieve the Google Meet link.")from None 
    meeting_uri =event .get ("hangoutLink")
    if meeting_uri :
        return meeting_uri 
    return next ((entry .get ("uri")for entry in event .get ("conferenceData",{}).get ("entryPoints",[])if entry .get ("entryPointType")=="video"and entry .get ("uri")),None ,)
def _token_meeting (token :str ):
    token_hash =hashlib .sha256 (token .encode ()).hexdigest ()
    with get_connection ()as conn ,conn .cursor ()as cur :
        cur .execute ("""
            SELECT m.id, m.advisor_id, m.meeting_date, m.duration_minutes,
                   m.completion_status, m.google_event_id, a.username,
                   m.meeting_uri
            FROM t_meetings m
            JOIN t_advisors a ON a.id = m.advisor_id
            WHERE m.reschedule_token_hash = %s
            """,(token_hash ,),)
        meeting =cur .fetchone ()
    if meeting is None or str (meeting [4 ])!="Scheduled":
        raise HTTPException (status_code =404 ,detail ="Booking not found.")
    return meeting 
def _bookable_slot_labels (advisor_id :int ,selected_date :date ,duration_minutes :int ,exclude_meeting_id :int |None =None ,)->list [str ]:
    """Start times a client can book on selected_date, e.g. ["09:00 AM", ...].

    Uses the advisor's hours from the Availability page (default scheme, month,
    week and day schemes, breaks and vacation; see availability.py), minus their
    scheduled meetings. exclude_meeting_id leaves out a meeting being
    rescheduled so it doesn't block its own slot.
    """
    day_start =datetime .combine (selected_date ,time .min ,BOOKING_TIME_ZONE )
    day_end =day_start +timedelta (days =1 )
    with get_connection ()as conn ,conn .cursor ()as cur :
        rules ,overrides =_load_advisor_hours (cur ,advisor_id ,selected_date )
        cur .execute ("""
            SELECT meeting_date, duration_minutes
            FROM t_meetings
            WHERE advisor_id = %s AND completion_status = 'Scheduled'
              AND (CAST(%s AS BIGINT) IS NULL OR id <> CAST(%s AS BIGINT))
              AND meeting_date < %s
              AND meeting_date + duration_minutes * INTERVAL '1 minute' > %s
            """,(advisor_id ,exclude_meeting_id ,exclude_meeting_id ,day_end ,day_start ),)
        busy =[TimeWindow (start ,start +timedelta (minutes =minutes ))for start ,minutes in cur .fetchall ()]
    windows =AvailabilityDomainService .resolve_working_windows (rules =rules or FALLBACK_RULES ,overrides =overrides ,start_date =selected_date -timedelta (days =1 ),end_date =selected_date +timedelta (days =1 ),)
    duration =timedelta (minutes =duration_minutes )
    step =timedelta (minutes =SLOT_STEP_MINUTES )
    now =datetime .now (UTC )
    labels :list [str ]=[]
    for window in sorted (windows ,key =lambda w :w .start_at ):
        for free in window .subtract_many (busy ):
            slot =max (free .start_at ,day_start )
            while slot +duration <=free .end_at and slot <day_end :
                label =slot .astimezone (BOOKING_TIME_ZONE ).strftime ("%I:%M %p")
                if slot >now and label not in labels :
                    labels .append (label )
                slot +=step 
    return labels 
def _load_advisor_hours (cur ,advisor_id :int ,selected_date :date )->tuple [list [AvailabilityRule ],list [AvailabilityOverride ]]:
    """The advisor's availability rules and the overrides around selected_date.

    Login uses integer advisor ids; their hours belong to the v2 membership
    linked through identities (see app/dependencies/advisor.py). Both lists are
    empty if the advisor has never opened the Availability page.
    """
    cur .execute ("SELECT set_config('app.bypass_rls', 'on', true)")
    cur .execute ("""
        SELECT m.organization_id, m.id
        FROM identities i
        JOIN memberships m ON m.identity_id = i.id AND m.status = 'active'
        WHERE i.issuer = %s AND i.subject = %s
        ORDER BY m.joined_at
        LIMIT 1
        """,(LEGACY_ADVISOR_ISSUER ,str (advisor_id )),)
    membership =cur .fetchone ()
    if membership is None :
        return [],[]
    org_id ,membership_id =membership 
    cur .execute ("""
        SELECT day_of_week, start_time, end_time, timezone, valid_from, valid_until
        FROM availability_rules
        WHERE organization_id = %s AND advisor_membership_id = %s AND is_active
        """,(org_id ,membership_id ),)
    rules =[AvailabilityRule (id =_NO_ID ,organization_id =org_id ,advisor_membership_id =membership_id ,day_of_week =dow ,start_time =start ,end_time =end ,timezone =zone ,valid_from =valid_from ,valid_until =valid_until ,)for dow ,start ,end ,zone ,valid_from ,valid_until in cur .fetchall ()]
    cur .execute ("""
        SELECT override_date, is_available, custom_window
        FROM availability_overrides
        WHERE organization_id = %s AND advisor_membership_id = %s
          AND override_date BETWEEN %s AND %s
        """,(org_id ,membership_id ,selected_date -timedelta (days =1 ),selected_date +timedelta (days =1 ),),)
    overrides =[AvailabilityOverride (id =_NO_ID ,organization_id =org_id ,advisor_membership_id =membership_id ,override_date =override_date ,is_available =is_available ,custom_window =(TimeWindow (window .lower ,window .upper )if window is not None else None ),)for override_date ,is_available ,window in cur .fetchall ()]
    return rules ,overrides 
def _require_bookable_slot (advisor_id :int ,start :datetime ,duration_minutes :int ,exclude_meeting_id :int |None =None ,)->None :
    """409 unless start is one of the times offered on its date."""
    local_start =start .astimezone (BOOKING_TIME_ZONE )
    label =local_start .strftime ("%I:%M %p")
    if (local_start .second or local_start .microsecond or label not in _bookable_slot_labels (advisor_id ,local_start .date (),duration_minutes ,exclude_meeting_id )):
        raise HTTPException (status_code =409 ,detail ="Time slot is unavailable.")
@public_router .get ("/availability/{advisor_id}")
def get_booking_availability (advisor_id :int ,selected_date :date ,duration_minutes :int =Query (default =45 ,ge =15 ,le =240 ),):
    return _bookable_slot_labels (advisor_id ,selected_date ,duration_minutes )
@public_router .get ("/manage/{token}")
def get_managed_booking (token :str ):
    meeting =_token_meeting (token )
    meeting_uri =meeting [7 ]
    if not meeting_uri and meeting [5 ]:
        meeting_uri =_get_calendar_event_meeting_uri (meeting [1 ],meeting [5 ])
        if meeting_uri :
            with get_connection ()as conn ,conn .cursor ()as cur :
                cur .execute ("UPDATE t_meetings SET meeting_uri = %s WHERE id = %s",(meeting_uri ,meeting [0 ]),)
                conn .commit ()
    return {"meeting_date":meeting [2 ],"advisor_name":meeting [6 ],"duration_minutes":meeting [3 ],"meeting_uri":meeting_uri ,}
@public_router .get ("/manage/{token}/availability")
def get_managed_booking_availability (token :str ,selected_date :date ):
    meeting =_token_meeting (token )
    return _bookable_slot_labels (meeting [1 ],selected_date ,meeting [3 ])
@public_router .post ("/manage/{token}/reschedule")
def reschedule_managed_booking (token :str ,payload :PublicRescheduleRequest ):
    token_hash =hashlib .sha256 (token .encode ()).hexdigest ()
    new_start =payload .new_start .astimezone (UTC )
    with get_connection ()as conn ,conn .cursor ()as cur :
        cur .execute ("SELECT advisor_id FROM t_meetings WHERE reschedule_token_hash = %s",(token_hash ,),)
        owner =cur .fetchone ()
        if owner is None :
            raise HTTPException (status_code =404 ,detail ="Booking not found.")
        advisor_id =owner [0 ]
        cur .execute ("SELECT pg_advisory_xact_lock(%s, %s)",(26 ,advisor_id ))
        cur .execute ("""SELECT m.id, m.advisor_id, m.meeting_date, m.duration_minutes,
                      m.completion_status, m.google_event_id, m.meeting_uri
               FROM t_meetings m WHERE m.reschedule_token_hash = %s FOR UPDATE""",(token_hash ,),)
        meeting =cur .fetchone ()
        if meeting is None or str (meeting [4 ])!="Scheduled":
            raise HTTPException (status_code =404 ,detail ="Booking not found.")
        (meeting_id ,advisor_id ,current_start ,duration_minutes ,_ ,event_id ,meeting_uri ,)=meeting 
        if current_start <=datetime .now (UTC ):
            raise HTTPException (status_code =409 ,detail ="Past meetings cannot be rescheduled.")
        if new_start <=datetime .now (UTC ):
            raise HTTPException (status_code =422 ,detail ="Meeting must be in the future.")
        _require_bookable_slot (advisor_id ,new_start ,duration_minutes ,meeting_id )
        if event_id and not meeting_uri :
            meeting_uri =_get_calendar_event_meeting_uri (advisor_id ,event_id )
        calendar_updated =False 
        if event_id :
            calendar_updated =update_calendar_event_time (advisor_id ,event_id ,new_start ,duration_minutes )
            if not meeting_uri :
                meeting_uri =_get_calendar_event_meeting_uri (advisor_id ,event_id )
        cur .execute ("""UPDATE t_meetings
               SET meeting_date = %s, meeting_uri = COALESCE(meeting_uri, %s),
                   updated_at = NOW()
               WHERE id = %s""",(new_start ,meeting_uri ,meeting_id ),)
    manage_url =f"{settings .FRONTEND_URL .rstrip ('/')}/manage-booking/{token }"
    notify_client_rescheduled (meeting_id ,new_start ,meeting_uri ,manage_url )
    notify_advisor_rescheduled (meeting_id ,new_start ,meeting_uri )
    return {"meeting_date":new_start ,"meeting_uri":meeting_uri ,"notification_status":"calendar_updated"if calendar_updated else "no_calendar_event",}
def _insert_event (calendar ,calendar_id :str ,event_body :dict )->dict :
    return (calendar .events ().insert (calendarId =calendar_id ,body =event_body ,conferenceDataVersion =1 ,sendUpdates ="all",).execute ())
def _create_orbit_calendar (calendar ,advisor_id :int )->str :
    created =(calendar .calendars ().insert (body ={"summary":ORBIT_CALENDAR_NAME }).execute ())
    with get_connection ()as conn ,conn .cursor ()as cur :
        cur .execute ("UPDATE google_oauth_credentials SET calendar_id = %s WHERE advisor_id = %s",(created ["id"],advisor_id ),)
        conn .commit ()
    return created ["id"]
def _load_calendar_id (advisor_id :int )->str |None :
    with get_connection ()as conn ,conn .cursor ()as cur :
        cur .execute ("SELECT calendar_id FROM google_oauth_credentials WHERE advisor_id = %s",(advisor_id ,),)
        row =cur .fetchone ()
    return row [0 ]if row else None

# === /home/lugia/code/soen490/real-book/backend/app/api/v2/routers/google_oauth.py ===
"""Connecting an advisor's Google account (OAuth 2.0) and storing its tokens.

The Google Meet and Calendar routes in google_meet_integration.py use
get_valid_credentials() from here to act on the advisor's behalf.
"""
import json 
from fastapi import APIRouter ,Cookie ,Depends ,HTTPException 
from fastapi .responses import RedirectResponse 
from google .auth .exceptions import RefreshError 
from google .auth .transport .requests import Request as GoogleRequest 
from google .oauth2 .credentials import Credentials 
from google_auth_oauthlib .flow import Flow 
from app .api .versions import APIVersion ,api_prefix 
from app .auth import get_current_advisor 
from app .core .config import settings 
from app .core .security .token_cipher import InvalidToken ,decrypt_token ,encrypt_token 
from app .dependencies .db import get_connection 
from app .observability .logging_config import get_logger 
logger =get_logger ("google_oauth")
API_VERSION =APIVersion .V2 
SCOPES =["https://www.googleapis.com/auth/meetings.space.created","https://www.googleapis.com/auth/calendar.app.created",]
OAUTH_STATE_COOKIE ="google_oauth_state"
OAUTH_STATE_MAX_AGE =600 
router =APIRouter (prefix ="/google-oauth",tags =["Google OAuth"],dependencies =[Depends (get_current_advisor )],)
ROUTE_PATH =f"{api_prefix (API_VERSION )}{router .prefix }"
@router .get ("/authorize")
def authorize ():
    flow =_build_flow ()
    authorization_url ,state =flow .authorization_url (access_type ="offline",prompt ="consent",)
    response =RedirectResponse (authorization_url )
    response .set_cookie (key =OAUTH_STATE_COOKIE ,value =f"{state }:{flow .code_verifier }",max_age =OAUTH_STATE_MAX_AGE ,httponly =True ,secure =settings .COOKIE_SECURE ,samesite ="lax",path =ROUTE_PATH ,)
    return response 
@router .get ("/oauth2callback")
def oauth2callback (code :str |None =None ,state :str |None =None ,error :str |None =None ,oauth_state :str =Cookie (default ="",alias =OAUTH_STATE_COOKIE ),advisor :dict [str ,int ]=Depends (get_current_advisor ),):
    stored_state ,_ ,code_verifier =oauth_state .partition (":")
    if error =="access_denied":
        raise HTTPException (status_code =403 ,detail ="Google authorization denied.")
    if error :
        raise HTTPException (status_code =400 ,detail ="Google authorization failed.")
    if not code or not state or not stored_state or state !=stored_state :
        raise HTTPException (status_code =400 ,detail ="Invalid OAuth state.")
    flow =_build_flow (state =state ,code_verifier =code_verifier )
    try :
        flow .fetch_token (code =code )
    except Exception :
        logger .exception ("Google OAuth token exchange failed")
        raise HTTPException (status_code =400 ,detail ="Google authorization failed.")from None 
    save_credentials (advisor ["id"],flow .credentials )
    response =RedirectResponse (f"{api_prefix (API_VERSION )}{router .url_path_for ('authorized')}",status_code =303 ,)
    response .delete_cookie (OAUTH_STATE_COOKIE ,path =ROUTE_PATH )
    return response 
@router .get ("/authorized")
def authorized ():
    return {"message":"Google authorization has been given."}
@router .get ("/status")
def connection_status (advisor :dict [str ,int ]=Depends (get_current_advisor )):
    return {"connected":load_credentials (advisor ["id"])is not None }
def get_valid_credentials (advisor_id :int )->Credentials :
    """The advisor's Google credentials, refreshed if needed.

    Raises 409 if the advisor hasn't connected Google or must reconnect.
    """
    creds =load_credentials (advisor_id )
    if creds is None :
        raise HTTPException (status_code =409 ,detail ="Google account not connected.")
    if not creds .valid :
        try :
            creds .refresh (GoogleRequest ())
        except RefreshError :
            raise HTTPException (status_code =409 ,detail ="Google account must be reconnected.")from None 
        save_credentials (advisor_id ,creds )
    return creds 
def load_credentials (advisor_id :int )->Credentials |None :
    with get_connection ()as conn ,conn .cursor ()as cur :
        cur .execute ("SELECT credentials FROM google_oauth_credentials WHERE advisor_id = %s",(advisor_id ,),)
        row =cur .fetchone ()
    if row is None :
        return None 
    try :
        info =json .loads (decrypt_token (row [0 ]))
    except InvalidToken :
        logger .warning ("Stored Google credentials could not be decrypted")
        return None 
    return Credentials .from_authorized_user_info (info ,SCOPES )
def save_credentials (advisor_id :int ,creds :Credentials )->None :
    with get_connection ()as conn ,conn .cursor ()as cur :
        cur .execute ("""
                INSERT INTO google_oauth_credentials (advisor_id, credentials)
                VALUES (%s, %s)
                ON CONFLICT (advisor_id) DO UPDATE
                SET credentials = EXCLUDED.credentials, updated_at = NOW()
                """,(advisor_id ,encrypt_token (creds .to_json ())),)
        conn .commit ()
def _build_flow (state :str |None =None ,code_verifier :str |None =None )->Flow :
    try :
        flow =Flow .from_client_secrets_file (settings .GOOGLE_CLIENT_SECRETS_FILE ,scopes =SCOPES ,state =state ,code_verifier =code_verifier or None ,autogenerate_code_verifier =code_verifier is None ,)
    except FileNotFoundError :
        raise HTTPException (status_code =503 ,detail ="Google integration is not configured.")from None 
    flow .redirect_uri =(f"{settings .api_url (API_VERSION )}{router .url_path_for ('oauth2callback')}")
    return flow

# === /home/lugia/code/soen490/real-book/backend/app/dependencies/advisor.py ===
"""Links a logged-in (v1) advisor to their v2 organization and membership.

Login still issues a token for an integer t_advisors id, but v2 routes need the
advisor's organization, default subscription and membership. Each v1 advisor gets
an identity with issuer LEGACY_ADVISOR_ISSUER and subject "<advisor id>"; issuer
and subject are what identities are designed to be looked up by (email is never
used as an authorization id). The first time an advisor uses a v2 route, their
identity, organization, default subscription, membership and advisor profile are
created in one transaction.
"""
from typing import Any 
from uuid import UUID 
from fastapi import Depends ,HTTPException 
from sqlalchemy import text 
from sqlalchemy .ext .asyncio import AsyncSession 
from app .auth import get_current_advisor 
from app .dependencies .uow import get_uow 
from app .domain .uow import AbstractUnitOfWork 
LEGACY_ADVISOR_ISSUER ="orbit:v1-advisor"
PROVISION_LOCK_NAMESPACE =27 
_FIND_MEMBERSHIP =text ("""
    SELECT m.organization_id, m.id AS membership_id, s.id AS subscription_id
    FROM identities i
    JOIN memberships m ON m.identity_id = i.id AND m.status = 'active'
    JOIN subscriptions s
      ON s.organization_id = m.organization_id
     AND s.is_default = TRUE
     AND s.status = 'active'
    WHERE i.issuer = :issuer AND i.subject = :subject
    ORDER BY m.joined_at
    LIMIT 1
    """)
async def get_current_membership (advisor :dict [str ,int ]=Depends (get_current_advisor ),uow :AbstractUnitOfWork =Depends (get_uow ),)->dict [str ,Any ]:
    """The logged-in advisor's v2 ids, provisioning them on first use."""
    advisor_id =advisor ["id"]
    params ={"issuer":LEGACY_ADVISOR_ISSUER ,"subject":str (advisor_id )}
    async with uow :
        await uow .set_tenant_context (None ,bypass_rls =True ,actor_id =str (advisor_id ),actor_type ="system")
        session =_session (uow )
        found =(await session .execute (_FIND_MEMBERSHIP ,params )).mappings ().first ()
        if found is None :
            await session .execute (text ("SELECT pg_advisory_xact_lock(:ns, :id)"),{"ns":PROVISION_LOCK_NAMESPACE ,"id":advisor_id },)
            found =(await session .execute (_FIND_MEMBERSHIP ,params )).mappings ().first ()
        if found is None :
            ids =await _provision (session ,advisor_id )
            await uow .commit ()
        else :
            ids ={key :found [key ]for key in _ID_KEYS }
    return {"id":advisor_id ,**ids }
_ID_KEYS =("organization_id","subscription_id","membership_id")
async def _provision (session :AsyncSession ,advisor_id :int )->dict [str ,UUID ]:
    username =(await session .execute (text ("SELECT username FROM t_advisors WHERE id = :id"),{"id":advisor_id })).scalar_one_or_none ()
    if username is None :
        raise HTTPException (status_code =401 ,detail ="Not authenticated.")
    identity_id =(await session .execute (text ("INSERT INTO identities (issuer, subject, status) "  "VALUES (:issuer, :subject, 'active') RETURNING id"),{"issuer":LEGACY_ADVISOR_ISSUER ,"subject":str (advisor_id )},)).scalar_one ()
    organization_id =(await session .execute (text ("INSERT INTO organizations (name, owner_identity_id, status) "  "VALUES (:name, :owner, 'active') RETURNING id"),{"name":f"{username }'s practice","owner":identity_id },)).scalar_one ()
    subscription_id =(await session .execute (text ("INSERT INTO subscriptions "  "(organization_id, name, purpose, is_default, status) "  "VALUES (:org, 'Default', 'default', TRUE, 'active') RETURNING id"),{"org":organization_id },)).scalar_one ()
    membership_id =(await session .execute (text ("INSERT INTO memberships (organization_id, identity_id, status) "  "VALUES (:org, :identity, 'active') RETURNING id"),{"org":organization_id ,"identity":identity_id },)).scalar_one ()
    await session .execute (text ("INSERT INTO advisor_profiles (organization_id, membership_id, display_name) "  "VALUES (:org, :membership, :name)"),{"org":organization_id ,"membership":membership_id ,"name":username },)
    return {"organization_id":organization_id ,"subscription_id":subscription_id ,"membership_id":membership_id ,}
def _session (uow :AbstractUnitOfWork )->AsyncSession :
    session =getattr (uow ,"_session",None )
    if session is None :
        raise RuntimeError ("UnitOfWork session is not active.")
    return session

# === /home/lugia/code/soen490/real-book/backend/app/services/availability.py ===
import calendar 
from collections import defaultdict 
from datetime import date ,datetime ,timedelta 
from zoneinfo import ZoneInfo 
from app .domain .entities import AvailabilityOverride ,AvailabilityRule ,MeetingType 
from app .domain .structs import BookableSlot ,DailyAvailabilitySummary ,TimeWindow 
def rules_for_date (rules :list [AvailabilityRule ],day :date )->tuple [list [AvailabilityRule ],bool ]:
    """
    the weekly rules that apply on day, and whether they are the default scheme.
    rules without valid_until are the default scheme. dated rules (a month or week
    scheme) replace the default for every day in their range, and the shortest
    range wins so a week beats a month.
    """
    active =[rule for rule in rules if rule .is_active and rule .valid_from <=day and (rule .valid_until is None or day <=rule .valid_until )]
    dated =[rule for rule in active if rule .valid_until is not None ]
    if dated :
        def span (rule :AvailabilityRule )->tuple [int ,date ]:
            assert rule .valid_until is not None 
            return (rule .valid_until -rule .valid_from ).days ,rule .valid_from 
        best =min (span (rule )for rule in dated )
        chosen =[rule for rule in dated if span (rule )==best ]
    else :
        chosen =active 
    pg_dow =(day .weekday ()+1 )%7 
    return [rule for rule in chosen if rule .day_of_week ==pg_dow ],not dated 
class AvailabilityDomainService :
    """
    Stateless service that computes booking times from
    advisor availability rules in their tz, applying overrides,
    and checking busy blocks.
    """
    @staticmethod 
    def resolve_working_windows (*,rules :list [AvailabilityRule ],overrides :list [AvailabilityOverride ],start_date :date ,end_date :date ,)->list [TimeWindow ]:
        """
        find the working hours for each day
        apply custom hours and remove blocked time ranges
        """
        overrides_by_date :dict [date ,list [AvailabilityOverride ]]=defaultdict (list )
        for override in overrides :
            overrides_by_date [override .override_date ].append (override )
        working_windows :list [TimeWindow ]=[]
        current_date =start_date 
        while current_date <=end_date :
            todays_overrides =overrides_by_date .get (current_date ,[])
            has_full_day_blackout =any (not ov .is_available and ov .custom_window is None for ov in todays_overrides )
            if has_full_day_blackout :
                current_date +=timedelta (days =1 )
                continue 
            positive_overrides =[ov .custom_window for ov in todays_overrides if ov .is_available and ov .custom_window is not None ]
            if positive_overrides :
                daily_windows =positive_overrides 
            else :
                daily_windows =[]
                todays_rules ,_ =rules_for_date (rules ,current_date )
                for rule in todays_rules :
                    tz =ZoneInfo (rule .timezone )
                    local_start =datetime .combine (current_date ,rule .start_time ,tzinfo =tz )
                    local_end =datetime .combine (current_date ,rule .end_time ,tzinfo =tz )
                    daily_windows .append (TimeWindow (local_start ,local_end ))
            partial_blackouts =[ov .custom_window for ov in todays_overrides if not ov .is_available and ov .custom_window is not None ]
            for win in daily_windows :
                working_windows .extend (win .subtract_many (partial_blackouts ))
            current_date +=timedelta (days =1 )
        return working_windows 
    @classmethod 
    def compute_available_slots (cls ,*,rules :list [AvailabilityRule ],overrides :list [AvailabilityOverride ],busy_windows :list [TimeWindow ],meeting_type :MeetingType ,start_date :date ,end_date :date ,now :datetime ,)->list [BookableSlot ]:
        """
        Computes exact bookable slots in UTC across [start_date, end_date].
        Guarantees:
          1. slot_window falls completely inside an active working_window.
          2. reserved_window (slot + before/after buffers) does NOT overlap any busy_window.
          3. slot_window.start_at respects minimum_notice_minutes and max_days_in_advance.
        """
        working_windows =cls .resolve_working_windows (rules =rules ,overrides =overrides ,start_date =start_date ,end_date =end_date ,)
        duration_delta =timedelta (minutes =meeting_type .duration_minutes )
        step_delta =timedelta (minutes =meeting_type .slot_interval_minutes )
        earliest_allowed =now +timedelta (minutes =meeting_type .minimum_notice_minutes )
        latest_allowed =now +timedelta (days =meeting_type .max_days_in_advance )
        sorted_busy =sorted (busy_windows ,key =lambda b :b .start_at )
        slots :list [BookableSlot ]=[]
        for work_win in working_windows :
            cursor =work_win .start_at 
            while cursor +duration_delta <=work_win .end_at :
                if earliest_allowed <=cursor <=latest_allowed :
                    candidate_slot =TimeWindow (cursor ,cursor +duration_delta )
                    candidate_reserved =meeting_type .buffers .expand (candidate_slot )
                    has_conflict =any (candidate_reserved .overlaps (busy )for busy in sorted_busy if busy .end_at >candidate_reserved .start_at and busy .start_at <candidate_reserved .end_at )
                    if not has_conflict :
                        slots .append (BookableSlot (slot_window =candidate_slot ,reserved_window =candidate_reserved ,))
                cursor +=step_delta 
        return slots 
    @classmethod 
    def compute_monthly_summary (cls ,*,rules :list [AvailabilityRule ],overrides :list [AvailabilityOverride ],busy_windows :list [TimeWindow ],meeting_type :MeetingType ,year :int ,month :int ,viewer_timezone :str ,now :datetime ,)->list [DailyAvailabilitySummary ]:
        """
        group available slots by date in the advisor's timezone
        return the slot count, earliest start and full slot list for each day
        """
        first_day =date (year ,month ,1 )
        last_day =date (year ,month ,calendar .monthrange (year ,month )[1 ])
        bookable_slots =cls .compute_available_slots (rules =rules ,overrides =overrides ,busy_windows =busy_windows ,meeting_type =meeting_type ,start_date =first_day -timedelta (days =1 ),end_date =last_day +timedelta (days =1 ),now =now ,)
        viewer_tz =ZoneInfo (viewer_timezone )
        slots_by_date :dict [date ,list [BookableSlot ]]=defaultdict (list )
        for slot in bookable_slots :
            local_date =slot .start_at .astimezone (viewer_tz ).date ()
            if first_day <=local_date <=last_day :
                slots_by_date [local_date ].append (slot )
        result :list [DailyAvailabilitySummary ]=[]
        day =first_day 
        while day <=last_day :
            day_slots =tuple (slots_by_date .get (day ,[]))
            result .append (DailyAvailabilitySummary (calendar_date =day ,total_available_slots =len (day_slots ),earliest_slot_start =day_slots [0 ].start_at if day_slots else None ,slots =day_slots ,))
            day +=timedelta (days =1 )
        return result

# === /home/lugia/code/soen490/real-book/backend/tests/test_google_meet_integration_v2.py ===
import hashlib 
import json 
from types import SimpleNamespace 
from unittest .mock import MagicMock 
import httplib2 
import pytest 
from fastapi import HTTPException 
from fastapi .testclient import TestClient 
from google .api_core .exceptions import PermissionDenied 
from google .auth .exceptions import RefreshError 
from googleapiclient .errors import HttpError 
from app .api .v2 .routers import google_meet_integration as gmi 
from app .api .v2 .routers import google_oauth as oauth 
from app .api .versions import APIVersion ,api_prefix 
from app .auth import create_access_token 
from app .core .security .token_cipher import decrypt_token ,encrypt_token 
from app .main import app 
API_VERSION =APIVersion .V2 
PREFIX =f"{api_prefix (API_VERSION )}/google-meet-integration"
CREDS_ROW =(encrypt_token (json .dumps ({"token":"t"})),)
client =TestClient (app ,headers ={"Authorization":f"Bearer {create_access_token (1 )}"},follow_redirects =False ,)
REAL_BOOKABLE_SLOT_LABELS =gmi ._bookable_slot_labels 
EVERY_FIVE_MINUTES =[f"{hour %12 or 12 :02d}:{minute :02d} {'AM'if hour <12 else 'PM'}"for hour in range (24 )for minute in range (0 ,60 ,5 )]
@pytest .fixture (autouse =True )
def any_time_is_bookable (monkeypatch ):
    """Route tests book any time unless they patch the slots themselves."""
    monkeypatch .setattr (gmi ,"_bookable_slot_labels",lambda *_args :list (EVERY_FIVE_MINUTES ))
@pytest .fixture (autouse =True )
def sent_emails (monkeypatch ):
    """Capture client emails in route tests."""
    emails =SimpleNamespace (confirmation =MagicMock (),rescheduled =MagicMock (),advisor_booking =MagicMock (),advisor_rescheduled =MagicMock (),)
    monkeypatch .setattr (gmi ,"send_booking_confirmation",emails .confirmation )
    monkeypatch .setattr (gmi ,"notify_client_rescheduled",emails .rescheduled )
    monkeypatch .setattr (gmi ,"notify_advisor_booking",emails .advisor_booking )
    monkeypatch .setattr (gmi ,"notify_advisor_rescheduled",emails .advisor_rescheduled )
    return emails 
@pytest .fixture 
def mock_db (monkeypatch ):
    conn =MagicMock ()
    cursor =MagicMock ()
    conn .__enter__ .return_value =conn 
    conn .cursor .return_value .__enter__ .return_value =cursor 
    cursor .connection =conn 
    monkeypatch .setattr (gmi ,"get_connection",lambda :conn )
    monkeypatch .setattr (oauth ,"get_connection",lambda :conn )
    return cursor 
@pytest .fixture 
def stored_creds (monkeypatch ):
    creds =MagicMock ()
    creds .valid =True 
    creds .to_json .return_value =json .dumps ({"token":"refreshed"})
    monkeypatch .setattr (oauth .Credentials ,"from_authorized_user_info",MagicMock (return_value =creds ))
    return creds 
@pytest .fixture 
def mock_meet (monkeypatch ):
    meet_client =MagicMock ()
    meet_client .create_space .return_value =SimpleNamespace (name ="spaces/abc",meeting_uri ="https://meet.google.com/abc-defg-hij",meeting_code ="abc-defg-hij",)
    monkeypatch .setattr (gmi .meet_v2 ,"SpacesServiceClient",MagicMock (return_value =meet_client ))
    return meet_client 
def test_routes_require_authentication ():
    anonymous =TestClient (app ,follow_redirects =False )
    assert anonymous .post (f"{PREFIX }/spaces").status_code ==401 
    assert anonymous .post (f"{PREFIX }/meetings").status_code ==401 
def test_create_space_without_connection_returns_409 (mock_db ):
    mock_db .fetchone .return_value =None 
    response =client .post (f"{PREFIX }/spaces")
    assert response .status_code ==409 
def test_create_space_returns_meeting_details (mock_db ,stored_creds ,mock_meet ):
    mock_db .fetchone .return_value =CREDS_ROW 
    response =client .post (f"{PREFIX }/spaces")
    assert response .status_code ==201 
    result =response .json ()
    assert result =={"name":"spaces/abc","meeting_uri":"https://meet.google.com/abc-defg-hij","meeting_code":"abc-defg-hij",}
    stored_creds .refresh .assert_not_called ()
    mock_meet .create_space .assert_called_once ()
def test_create_space_refreshes_and_saves_expired_credentials (mock_db ,stored_creds ,mock_meet ):
    mock_db .fetchone .return_value =CREDS_ROW 
    stored_creds .valid =False 
    response =client .post (f"{PREFIX }/spaces")
    assert response .status_code ==201 
    stored_creds .refresh .assert_called_once ()
    query ,params =mock_db .execute .call_args .args 
    assert "INSERT INTO google_oauth_credentials"in query 
    assert params [0 ]==1 
    assert decrypt_token (params [1 ])==json .dumps ({"token":"refreshed"})
def test_create_space_with_revoked_token_returns_409 (mock_db ,stored_creds ,mock_meet ):
    mock_db .fetchone .return_value =CREDS_ROW 
    stored_creds .valid =False 
    stored_creds .refresh .side_effect =RefreshError ("revoked")
    response =client .post (f"{PREFIX }/spaces")
    assert response .status_code ==409 
    mock_meet .create_space .assert_not_called ()
def test_create_space_meet_api_error_returns_502 (mock_db ,stored_creds ,mock_meet ):
    mock_db .fetchone .return_value =CREDS_ROW 
    mock_meet .create_space .side_effect =PermissionDenied ("nope")
    response =client .post (f"{PREFIX }/spaces")
    assert response .status_code ==502 
CLIENT_ROW =(1 ,)
NO_OVERLAP =(False ,)
MEETING_ROW =(42 ,)
EVENT ={"id":"evt123","summary":"Portfolio review","start":{"dateTime":"2026-11-10T14:00:00-05:00"},"end":{"dateTime":"2026-11-10T14:45:00-05:00"},"hangoutLink":"https://meet.google.com/abc-defg-hij","htmlLink":"https://www.google.com/calendar/event?eid=evt123","conferenceData":{"conferenceId":"abc-defg-hij"},}
def _http_error (status :int )->HttpError :
    return HttpError (httplib2 .Response ({"status":str (status )}),b"{}")
def _executed (mock_db ,sql :str ):
    return [call .args for call in mock_db .execute .call_args_list if sql in call .args [0 ]]
def _insert_calls (mock_db ):
    return _executed (mock_db ,"INSERT INTO t_meetings")
def _calendar_id_updates (mock_db ):
    return [params for _ ,params in _executed (mock_db ,"UPDATE google_oauth_credentials SET calendar_id")]
@pytest .fixture 
def mock_calendar (monkeypatch ):
    calendar =MagicMock ()
    calendar .events .return_value .insert .return_value .execute .return_value =EVENT 
    calendar .calendars .return_value .insert .return_value .execute .return_value ={"id":"orbit-cal"}
    build =MagicMock (return_value =calendar )
    monkeypatch .setattr (gmi ,"build",build )
    return calendar 
def test_create_meeting_schedules_calendar_event_with_meet (mock_db ,stored_creds ,mock_calendar ):
    mock_db .fetchone .side_effect =[CREDS_ROW ,CLIENT_ROW ,NO_OVERLAP ,("cal-1",),MEETING_ROW ,]
    response =client .post (f"{PREFIX }/meetings",json ={"client_id":7 ,"title":"Portfolio review","start":"2026-11-10T14:00:00-05:00","duration_minutes":45 ,},)
    assert response .status_code ==201 
    result =response .json ()
    assert result =={"meeting_id":42 ,"client_id":7 ,"event_id":"evt123","title":"Portfolio review","start":"2026-11-10T14:00:00-05:00","end":"2026-11-10T14:45:00-05:00","meeting_uri":"https://meet.google.com/abc-defg-hij","meeting_code":"abc-defg-hij","calendar_link":"https://www.google.com/calendar/event?eid=evt123",}
    mock_calendar .calendars .assert_not_called ()
    kwargs =mock_calendar .events .return_value .insert .call_args .kwargs 
    assert kwargs ["calendarId"]=="cal-1"
    assert kwargs ["conferenceDataVersion"]==1 
    assert kwargs ["sendUpdates"]=="all"
    body =kwargs ["body"]
    assert "attendees"not in body 
    assert body ["summary"]=="Portfolio review"
    assert body ["start"]=={"dateTime":"2026-11-10T14:00:00-05:00"}
    assert body ["end"]=={"dateTime":"2026-11-10T14:45:00-05:00"}
    create_request =body ["conferenceData"]["createRequest"]
    assert create_request ["conferenceSolutionKey"]=={"type":"hangoutsMeet"}
    assert create_request ["requestId"]
def test_create_meeting_saves_orbit_meeting (mock_db ,stored_creds ,mock_calendar ):
    mock_db .fetchone .side_effect =[CREDS_ROW ,CLIENT_ROW ,NO_OVERLAP ,("cal-1",),MEETING_ROW ,]
    response =client .post (f"{PREFIX }/meetings",json ={"client_id":7 ,"start":"2026-11-10T14:00:00-05:00"},)
    assert response .status_code ==201 
    [(_ ,client_params )]=_executed (mock_db ,"FROM t_clients")
    assert client_params ==(7 ,1 )
    [(_ ,params )]=_insert_calls (mock_db )
    (advisor_id ,client_id ,meeting_date ,meeting_uri ,meeting_code ,duration ,google_event_id ,token_hash ,)=params 
    assert (advisor_id ,client_id )==(1 ,7 )
    assert duration ==60 
    assert meeting_date .isoformat ()=="2026-11-10T14:00:00-05:00"
    assert meeting_uri =="https://meet.google.com/abc-defg-hij"
    assert meeting_code =="abc-defg-hij"
    assert google_event_id =="evt123"
    assert token_hash is None 
    mock_db .connection .commit .assert_called_once ()
def test_create_meeting_uses_defaults (mock_db ,stored_creds ,mock_calendar ):
    mock_db .fetchone .side_effect =[CREDS_ROW ,CLIENT_ROW ,NO_OVERLAP ,("cal-1",),MEETING_ROW ,]
    response =client .post (f"{PREFIX }/meetings",json ={"client_id":7 ,"start":"2026-11-10T19:00:00Z"})
    assert response .status_code ==201 
    body =mock_calendar .events .return_value .insert .call_args .kwargs ["body"]
    assert body ["summary"]=="Meeting"
    assert body ["end"]=={"dateTime":"2026-11-10T20:00:00+00:00"}
def test_create_meeting_for_unknown_client_returns_404 (mock_db ,stored_creds ,mock_calendar ):
    mock_db .fetchone .side_effect =[CREDS_ROW ,None ]
    response =client .post (f"{PREFIX }/meetings",json ={"client_id":99 ,"start":"2026-11-10T19:00:00Z"})
    assert response .status_code ==404 
    mock_calendar .events .assert_not_called ()
    assert _insert_calls (mock_db )==[]
def test_first_meeting_creates_orbit_calendar (mock_db ,stored_creds ,mock_calendar ):
    mock_db .fetchone .side_effect =[CREDS_ROW ,CLIENT_ROW ,NO_OVERLAP ,(None ,),MEETING_ROW ,]
    response =client .post (f"{PREFIX }/meetings",json ={"client_id":7 ,"start":"2026-11-10T19:00:00Z"})
    assert response .status_code ==201 
    mock_calendar .calendars .return_value .insert .assert_called_once_with (body ={"summary":gmi .ORBIT_CALENDAR_NAME })
    assert _calendar_id_updates (mock_db )==[("orbit-cal",1 )]
    kwargs =mock_calendar .events .return_value .insert .call_args .kwargs 
    assert kwargs ["calendarId"]=="orbit-cal"
def test_deleted_orbit_calendar_is_recreated (mock_db ,stored_creds ,mock_calendar ):
    mock_db .fetchone .side_effect =[CREDS_ROW ,CLIENT_ROW ,NO_OVERLAP ,("deleted-cal",),MEETING_ROW ,]
    mock_calendar .events .return_value .insert .return_value .execute .side_effect =[_http_error (404 ),EVENT ,]
    response =client .post (f"{PREFIX }/meetings",json ={"client_id":7 ,"start":"2026-11-10T19:00:00Z"})
    assert response .status_code ==201 
    calendar_ids =[call .kwargs ["calendarId"]for call in mock_calendar .events .return_value .insert .call_args_list ]
    assert calendar_ids ==["deleted-cal","orbit-cal"]
    assert _calendar_id_updates (mock_db )==[("orbit-cal",1 )]
@pytest .mark .parametrize ("payload",[{},{"start":"2026-11-10T14:00:00Z"},{"client_id":0 ,"start":"2026-11-10T14:00:00Z"},{"client_id":7 },{"client_id":7 ,"start":"2026-11-10T14:00:00"},{"client_id":7 ,"start":"not-a-date"},{"client_id":7 ,"start":"2026-11-10T14:00:00Z","duration_minutes":0 },{"client_id":7 ,"start":"2026-11-10T14:00:00Z","duration_minutes":24 *60 +1 ,},{"client_id":7 ,"start":"2026-11-10T14:00:00Z","title":""},],)
def test_create_meeting_rejects_invalid_payload (mock_db ,mock_calendar ,payload ):
    response =client .post (f"{PREFIX }/meetings",json =payload )
    assert response .status_code ==422 
    mock_db .execute .assert_not_called ()
    mock_calendar .events .assert_not_called ()
def test_create_meeting_without_connection_returns_409 (mock_db ,mock_calendar ):
    mock_db .fetchone .return_value =None 
    response =client .post (f"{PREFIX }/meetings",json ={"client_id":7 ,"start":"2026-11-10T14:00:00Z"})
    assert response .status_code ==409 
    assert _insert_calls (mock_db )==[]
    mock_calendar .events .assert_not_called ()
def test_create_meeting_calendar_api_error_returns_502 (mock_db ,stored_creds ,mock_calendar ):
    mock_db .fetchone .side_effect =[CREDS_ROW ,CLIENT_ROW ,NO_OVERLAP ,("cal-1",)]
    mock_calendar .events .return_value .insert .return_value .execute .side_effect =(_http_error (403 ))
    response =client .post (f"{PREFIX }/meetings",json ={"client_id":7 ,"start":"2026-11-10T14:00:00Z"})
    assert response .status_code ==502 
    assert _insert_calls (mock_db )==[]
public_client =TestClient (app )
BOOKING ={"email":"jane@example.com","name":"Jane Doe","phone_number":"555-0100","start":"2030-01-15T14:00:00-05:00",}
def test_list_bookable_advisors (mock_db ):
    mock_db .fetchall .return_value =[(1 ,"nsaba"),(4 ,"jsmith")]
    response =public_client .get (f"{PREFIX }/advisors")
    assert response .status_code ==200 
    assert response .json ()==[{"id":1 ,"username":"nsaba"},{"id":4 ,"username":"jsmith"},]
    mock_db .execute .assert_called_once ()
    query =mock_db .execute .call_args .args [0 ]
    assert "JOIN google_oauth_credentials"in query 
    assert "email"not in query 
def test_list_bookable_advisors_when_none_connected (mock_db ):
    mock_db .fetchall .return_value =[]
    response =public_client .get (f"{PREFIX }/advisors")
    assert response .status_code ==200 
    assert response .json ()==[]
@pytest .mark .parametrize ("duration",[14 ,241 ])
def test_public_availability_rejects_out_of_bounds_duration (mock_db ,duration ):
    response =public_client .get (f"{PREFIX }/availability/1",params ={"selected_date":"2030-06-01","duration_minutes":duration },)
    assert response .status_code ==422 
    mock_db .execute .assert_not_called ()
def test_book_meeting_rejects_an_overlapping_time (mock_db ,stored_creds ,mock_calendar ):
    mock_db .fetchone .side_effect =[CREDS_ROW ,(7 ,1 ),CLIENT_ROW ,(True ,)]
    response =public_client .post (f"{PREFIX }/book/1",json =BOOKING )
    assert response .status_code ==409 
    assert response .json ()=={"detail":"Time slot is unavailable."}
    [(_ ,lock_params )]=_executed (mock_db ,"pg_advisory_xact_lock")
    assert lock_params ==(26 ,1 )
    [(query ,params )]=_executed (mock_db ,"SELECT EXISTS")
    assert "completion_status = 'Scheduled'"in query 
    assert params [0 ]==1 
    mock_calendar .events .assert_not_called ()
    assert _insert_calls (mock_db )==[]
    mock_db .connection .commit .assert_not_called ()
def test_book_meeting_for_existing_client (mock_db ,stored_creds ,mock_calendar ):
    mock_db .fetchone .side_effect =[CREDS_ROW ,(7 ,1 ),CLIENT_ROW ,NO_OVERLAP ,("cal-1",),MEETING_ROW ,]
    response =public_client .post (f"{PREFIX }/book/1",json =BOOKING )
    assert response .status_code ==201 
    result =response .json ()
    assert result =={"meeting_id":42 ,"title":"Portfolio review","start":"2026-11-10T14:00:00-05:00","end":"2026-11-10T14:45:00-05:00","meeting_uri":"https://meet.google.com/abc-defg-hij","meeting_code":"abc-defg-hij","reschedule_token":result ["reschedule_token"],}
    assert len (result ["reschedule_token"])>=40 
    kwargs =mock_calendar .events .return_value .insert .call_args .kwargs 
    assert kwargs ["calendarId"]=="cal-1"
    assert kwargs ["sendUpdates"]=="all"
    body =kwargs ["body"]
    assert body ["attendees"]==[{"email":"jane@example.com","displayName":"Jane Doe"}]
    assert body ["summary"]=="Meeting"
    assert body ["start"]=={"dateTime":"2030-01-15T14:00:00-05:00"}
    assert body ["end"]=={"dateTime":"2030-01-15T15:00:00-05:00"}
    assert f"/manage-booking/{result ['reschedule_token']}"in body ["description"]
    assert _executed (mock_db ,"INSERT INTO t_clients")==[]
    [(_ ,params )]=_insert_calls (mock_db )
    assert params [:2 ]==(1 ,7 )
    assert params [3 :7 ]==("https://meet.google.com/abc-defg-hij","abc-defg-hij",60 ,"evt123",)
    assert params [7 ]==hashlib .sha256 (result ["reschedule_token"].encode ()).hexdigest ()
    assert result ["reschedule_token"]not in params 
def test_book_meeting_creates_new_client (mock_db ,stored_creds ,mock_calendar ):
    mock_db .fetchone .side_effect =[CREDS_ROW ,None ,(8 ,),CLIENT_ROW ,NO_OVERLAP ,("cal-1",),MEETING_ROW ,]
    response =public_client .post (f"{PREFIX }/book/1",json =BOOKING )
    assert response .status_code ==201 
    [(_ ,client_params )]=_executed (mock_db ,"INSERT INTO t_clients")
    assert client_params ==("Jane Doe","jane@example.com","555-0100",1 )
    [(_ ,meeting_params )]=_insert_calls (mock_db )
    assert meeting_params [:2 ]==(1 ,8 )
def test_book_meeting_uses_title_and_duration (mock_db ,stored_creds ,mock_calendar ):
    mock_db .fetchone .side_effect =[CREDS_ROW ,(7 ,1 ),CLIENT_ROW ,NO_OVERLAP ,("cal-1",),MEETING_ROW ,]
    response =public_client .post (f"{PREFIX }/book/1",json ={**BOOKING ,"title":"Retirement planning","duration_minutes":30 },)
    assert response .status_code ==201 
    body =mock_calendar .events .return_value .insert .call_args .kwargs ["body"]
    assert body ["summary"]=="Retirement planning"
    assert body ["end"]=={"dateTime":"2030-01-15T14:30:00-05:00"}
    assert "/manage-booking/"in body ["description"]
    [(_ ,params )]=_insert_calls (mock_db )
    assert params [5 ]==30 
def test_book_meeting_puts_notes_in_the_event (mock_db ,stored_creds ,mock_calendar ):
    mock_db .fetchone .side_effect =[CREDS_ROW ,(7 ,1 ),CLIENT_ROW ,NO_OVERLAP ,("cal-1",),MEETING_ROW ,]
    response =public_client .post (f"{PREFIX }/book/1",json ={**BOOKING ,"notes":"Questions about my RRSP"})
    assert response .status_code ==201 
    body =mock_calendar .events .return_value .insert .call_args .kwargs ["body"]
    assert body ["description"].startswith ("Questions about my RRSP")
def test_update_calendar_event_notifies_attendees (monkeypatch ):
    calendar =MagicMock ()
    monkeypatch .setattr (gmi ,"_load_calendar_id",lambda _advisor_id :"orbit-cal")
    monkeypatch .setattr (gmi ,"get_valid_credentials",lambda _advisor_id :object ())
    monkeypatch .setattr (gmi ,"build",MagicMock (return_value =calendar ))
    new_start =gmi .datetime (2030 ,6 ,1 ,13 ,30 ,tzinfo =gmi .UTC )
    assert gmi .update_calendar_event_time (1 ,"evt-1",new_start ,30 )is True 
    calendar .events .return_value .patch .assert_called_once_with (calendarId ="orbit-cal",eventId ="evt-1",body ={"start":{"dateTime":"2030-06-01T13:30:00+00:00"},"end":{"dateTime":"2030-06-01T14:00:00+00:00"},},sendUpdates ="all",)
def test_update_calendar_event_without_orbit_calendar_returns_false (monkeypatch ):
    monkeypatch .setattr (gmi ,"_load_calendar_id",lambda _advisor_id :None )
    build =MagicMock ()
    monkeypatch .setattr (gmi ,"build",build )
    assert (gmi .update_calendar_event_time (1 ,"evt-1",gmi .datetime (2030 ,6 ,1 ,13 ,30 ,tzinfo =gmi .UTC ),30 )is False )
    build .assert_not_called ()
@pytest .mark .parametrize ("status",[404 ,410 ])
def test_update_calendar_event_gone_returns_false (monkeypatch ,status ):
    calendar =MagicMock ()
    calendar .events .return_value .patch .return_value .execute .side_effect =_http_error (status )
    monkeypatch .setattr (gmi ,"_load_calendar_id",lambda _advisor_id :"orbit-cal")
    monkeypatch .setattr (gmi ,"get_valid_credentials",lambda _advisor_id :object ())
    monkeypatch .setattr (gmi ,"build",MagicMock (return_value =calendar ))
    assert (gmi .update_calendar_event_time (1 ,"deleted-event",gmi .datetime (2030 ,6 ,1 ,13 ,30 ,tzinfo =gmi .UTC ),30 )is False )
def test_update_calendar_event_google_error_returns_502 (monkeypatch ):
    calendar =MagicMock ()
    calendar .events .return_value .patch .return_value .execute .side_effect =_http_error (500 )
    monkeypatch .setattr (gmi ,"_load_calendar_id",lambda _advisor_id :"orbit-cal")
    monkeypatch .setattr (gmi ,"get_valid_credentials",lambda _advisor_id :object ())
    monkeypatch .setattr (gmi ,"build",MagicMock (return_value =calendar ))
    with pytest .raises (HTTPException )as error :
        gmi .update_calendar_event_time (1 ,"evt-1",gmi .datetime (2030 ,6 ,1 ,13 ,30 ,tzinfo =gmi .UTC ),30 )
    assert error .value .status_code ==502 
def _public_token_meeting (status ="Scheduled",event_id =None ,meeting_uri =None ):
    return (42 ,1 ,gmi .datetime (2030 ,5 ,30 ,10 ,tzinfo =gmi .UTC ),30 ,status ,event_id ,"Advisor One",meeting_uri ,)
def _reschedule_row (start =None ,event_id =None ,meeting_uri =None ):
    start =start or gmi .datetime (2030 ,5 ,30 ,10 ,tzinfo =gmi .UTC )
    return (42 ,1 ,start ,30 ,"Scheduled",event_id ,meeting_uri )
def test_manage_booking_returns_only_public_meeting_details (mock_db ):
    mock_db .fetchone .return_value =_public_token_meeting (event_id ="private-event",meeting_uri ="https://meet.google.com/abc")
    response =public_client .get (f"{PREFIX }/manage/secret-token")
    assert response .status_code ==200 
    assert response .json ()=={"meeting_date":"2030-05-30T10:00:00+00:00","advisor_name":"Advisor One","duration_minutes":30 ,"meeting_uri":"https://meet.google.com/abc",}
@pytest .mark .parametrize ("token_row",[None ,_public_token_meeting ("Cancelled"),_public_token_meeting ("Completed")],)
def test_manage_booking_hides_invalid_cancelled_and_completed_tokens (mock_db ,token_row ):
    mock_db .fetchone .return_value =token_row 
    response =public_client .get (f"{PREFIX }/manage/tampered")
    assert response .status_code ==404 
    assert response .json ()["detail"]=="Booking not found."
def test_public_token_reschedules_only_its_meeting (mock_db ,monkeypatch ):
    mock_db .fetchone .side_effect =[(1 ,),_reschedule_row (),]
    available =MagicMock (return_value =["09:30 AM"])
    monkeypatch .setattr (gmi ,"_bookable_slot_labels",available )
    token ="one-meeting-secret"
    response =public_client .post (f"{PREFIX }/manage/{token }/reschedule",json ={"new_start":"2030-06-01T09:30:00-04:00"},)
    assert response .status_code ==200 
    assert response .json ()["notification_status"]=="no_calendar_event"
    query ,params =mock_db .execute .call_args_list [0 ].args 
    assert "WHERE reschedule_token_hash = %s"in query 
    assert params ==(hashlib .sha256 (token .encode ()).hexdigest (),)
    update_query ,update_params =mock_db .execute .call_args_list [-1 ].args 
    assert "UPDATE t_meetings"in update_query 
    assert update_params [2 ]==42 
    available .assert_called_once_with (1 ,gmi .date (2030 ,6 ,1 ),30 ,42 )
def test_public_token_rejects_a_taken_slot (mock_db ,monkeypatch ):
    mock_db .fetchone .side_effect =[(1 ,),_reschedule_row (),]
    monkeypatch .setattr (gmi ,"_bookable_slot_labels",lambda *_args :[])
    response =public_client .post (f"{PREFIX }/manage/a-secret/reschedule",json ={"new_start":"2030-06-01T09:30:00-04:00"},)
    assert response .status_code ==409 
    assert not any ("UPDATE t_meetings"in call .args [0 ]for call in mock_db .execute .call_args_list )
def test_public_token_still_reschedules_when_google_event_is_gone (mock_db ,monkeypatch ):
    mock_db .fetchone .side_effect =[(1 ,),_reschedule_row (event_id ="deleted-event"),]
    monkeypatch .setattr (gmi ,"_bookable_slot_labels",lambda *_args :["09:30 AM"])
    patch_event =MagicMock (return_value =False )
    monkeypatch .setattr (gmi ,"update_calendar_event_time",patch_event )
    monkeypatch .setattr (gmi ,"_get_calendar_event_meeting_uri",lambda *_args :None )
    response =public_client .post (f"{PREFIX }/manage/a-secret/reschedule",json ={"new_start":"2030-06-01T09:30:00-04:00"},)
    assert response .status_code ==200 
    assert response .json ()["notification_status"]=="no_calendar_event"
    patch_event .assert_called_once_with (1 ,"deleted-event",gmi .datetime (2030 ,6 ,1 ,13 ,30 ,tzinfo =gmi .UTC ),30 )
    assert "UPDATE t_meetings"in mock_db .execute .call_args_list [-1 ].args [0 ]
def test_public_token_rejects_past_time (mock_db ,monkeypatch ):
    mock_db .fetchone .side_effect =[(1 ,),_reschedule_row (),]
    response =public_client .post (f"{PREFIX }/manage/a-secret/reschedule",json ={"new_start":"2020-06-01T09:30:00-04:00"},)
    assert response .status_code ==422 
    assert not any ("UPDATE t_meetings"in call .args [0 ]for call in mock_db .execute .call_args_list )
def test_public_token_rejects_meeting_that_already_started (mock_db ,monkeypatch ):
    mock_db .fetchone .side_effect =[(1 ,),_reschedule_row (start =gmi .datetime (2020 ,5 ,30 ,10 ,tzinfo =gmi .UTC )),]
    available =MagicMock (return_value =["09:30 AM"])
    monkeypatch .setattr (gmi ,"_bookable_slot_labels",available )
    response =public_client .post (f"{PREFIX }/manage/old-link/reschedule",json ={"new_start":"2030-06-01T09:30:00-04:00"},)
    assert response .status_code ==409 
    assert response .json ()["detail"]=="Past meetings cannot be rescheduled."
    available .assert_not_called ()
    assert not any ("UPDATE t_meetings"in call .args [0 ]for call in mock_db .execute .call_args_list )
def test_book_meeting_in_the_past_returns_422 (mock_db ,mock_calendar ):
    response =public_client .post (f"{PREFIX }/book/1",json ={**BOOKING ,"start":"2020-01-15T14:00:00-05:00"})
    assert response .status_code ==422 
    mock_db .execute .assert_not_called ()
    mock_calendar .events .assert_not_called ()
@pytest .mark .parametrize ("changes",[{"email":"not-an-email"},{"name":""},{"phone_number":""},{"phone_number":"5"*33 },{"start":"2030-01-15T14:00:00"},{"duration_minutes":0 },{"title":""},{"notes":"x"*2001 },],)
def test_book_meeting_rejects_invalid_payload (mock_db ,mock_calendar ,changes ):
    response =public_client .post (f"{PREFIX }/book/1",json ={**BOOKING ,**changes })
    assert response .status_code ==422 
    mock_db .execute .assert_not_called ()
def test_book_meeting_with_unconnected_advisor_returns_404 (mock_db ,mock_calendar ):
    mock_db .fetchone .return_value =None 
    response =public_client .post (f"{PREFIX }/book/99",json =BOOKING )
    assert response .status_code ==404 
    mock_calendar .events .assert_not_called ()
def test_book_meeting_with_another_advisors_client_returns_409 (mock_db ,stored_creds ,mock_calendar ):
    mock_db .fetchone .side_effect =[CREDS_ROW ,(7 ,2 )]
    response =public_client .post (f"{PREFIX }/book/1",json =BOOKING )
    assert response .status_code ==409 
    mock_calendar .events .assert_not_called ()
    assert _insert_calls (mock_db )==[]
def test_book_meeting_with_taken_phone_number_returns_409 (mock_db ,stored_creds ,mock_calendar ):
    mock_db .fetchone .side_effect =[CREDS_ROW ,None ]
    def execute (query ,params =None ):
        if "INSERT INTO t_clients"in query :
            raise gmi .UniqueViolation ()
    mock_db .execute .side_effect =execute 
    response =public_client .post (f"{PREFIX }/book/1",json =BOOKING )
    assert response .status_code ==409 
    mock_calendar .events .assert_not_called ()
def test_booking_emails_client_meet_and_manage_links (mock_db ,stored_creds ,mock_calendar ,sent_emails ):
    mock_db .fetchone .side_effect =[CREDS_ROW ,(7 ,1 ),CLIENT_ROW ,NO_OVERLAP ,("cal-1",),MEETING_ROW ,]
    response =public_client .post (f"{PREFIX }/book/1",json =BOOKING )
    assert response .status_code ==201 
    sent_emails .confirmation .assert_called_once ()
    to ,name ,_start ,meeting_uri ,manage_url =sent_emails .confirmation .call_args .args 
    assert to ==BOOKING ["email"]
    assert name ==BOOKING ["name"]
    assert meeting_uri ==response .json ()["meeting_uri"]
    assert manage_url .endswith (f"/manage-booking/{response .json ()['reschedule_token']}")
    sent_emails .advisor_booking .assert_called_once_with (42 ,gmi .datetime .fromisoformat (BOOKING ["start"]),response .json ()["meeting_uri"])
def test_public_reschedule_emails_client (mock_db ,monkeypatch ,sent_emails ):
    mock_db .fetchone .side_effect =[(1 ,),_reschedule_row (meeting_uri ="https://meet/x")]
    monkeypatch .setattr (gmi ,"_bookable_slot_labels",lambda *_args :["09:30 AM"])
    response =public_client .post (f"{PREFIX }/manage/a-secret/reschedule",json ={"new_start":"2030-06-01T09:30:00-04:00"},)
    assert response .status_code ==200 
    meeting_id ,new_start ,meeting_uri ,manage_url =(sent_emails .rescheduled .call_args .args )
    assert meeting_id ==42 
    assert new_start ==gmi .datetime (2030 ,6 ,1 ,13 ,30 ,tzinfo =gmi .UTC )
    assert meeting_uri =="https://meet/x"
    assert manage_url .endswith ("/manage-booking/a-secret")
    sent_emails .advisor_rescheduled .assert_called_once_with (42 ,gmi .datetime (2030 ,6 ,1 ,13 ,30 ,tzinfo =gmi .UTC ),"https://meet/x")
def test_rejected_public_reschedule_sends_no_email (mock_db ,monkeypatch ,sent_emails ):
    mock_db .fetchone .side_effect =[(1 ,),_reschedule_row ()]
    monkeypatch .setattr (gmi ,"_bookable_slot_labels",lambda *_args :[])
    response =public_client .post (f"{PREFIX }/manage/a-secret/reschedule",json ={"new_start":"2030-06-01T09:30:00-04:00"},)
    assert response .status_code ==409 
    sent_emails .rescheduled .assert_not_called ()
EVENT_WITHOUT_MEET_LINK ={k :v for k ,v in EVENT .items ()if k !="hangoutLink"}
def test_book_meeting_looks_up_and_saves_late_meet_link (monkeypatch ,mock_db ,stored_creds ,mock_calendar ,sent_emails ):
    mock_calendar .events .return_value .insert .return_value .execute .return_value =(EVENT_WITHOUT_MEET_LINK )
    lookup =MagicMock (return_value ="https://meet.google.com/late-link")
    monkeypatch .setattr (gmi ,"_get_calendar_event_meeting_uri",lookup )
    mock_db .fetchone .side_effect =[CREDS_ROW ,(7 ,1 ),CLIENT_ROW ,NO_OVERLAP ,("cal-1",),MEETING_ROW ,]
    response =public_client .post (f"{PREFIX }/book/1",json =BOOKING )
    assert response .status_code ==201 
    assert response .json ()["meeting_uri"]=="https://meet.google.com/late-link"
    lookup .assert_called_once_with (1 ,"evt123")
    [(_ ,params )]=_executed (mock_db ,"UPDATE t_meetings SET meeting_uri")
    assert params ==("https://meet.google.com/late-link",42 )
    assert (sent_emails .confirmation .call_args .args [3 ]=="https://meet.google.com/late-link")
    sent_emails .advisor_booking .assert_called_once ()
def test_book_meeting_without_meet_link_skips_update (monkeypatch ,mock_db ,stored_creds ,mock_calendar ,sent_emails ):
    mock_calendar .events .return_value .insert .return_value .execute .return_value =(EVENT_WITHOUT_MEET_LINK )
    monkeypatch .setattr (gmi ,"_get_calendar_event_meeting_uri",MagicMock (return_value =None ))
    mock_db .fetchone .side_effect =[CREDS_ROW ,(7 ,1 ),CLIENT_ROW ,NO_OVERLAP ,("cal-1",),MEETING_ROW ,]
    response =public_client .post (f"{PREFIX }/book/1",json =BOOKING )
    assert response .status_code ==201 
    assert response .json ()["meeting_uri"]is None 
    assert _executed (mock_db ,"UPDATE t_meetings SET meeting_uri")==[]
    assert sent_emails .confirmation .call_args .args [3 ]is None 
MEMBERSHIP_ROW =(gmi .uuid .uuid4 (),gmi .uuid .uuid4 ())
WEEKDAY_9_TO_5 =[(dow ,gmi .time (9 ),gmi .time (17 ),"America/New_York",gmi .date (1970 ,1 ,1 ),None )for dow in range (1 ,6 )]
def _slots (mock_db ,monkeypatch ,*,membership ,rules =(),overrides =(),busy =()):
    """Run the real slot logic for Wednesday June 5 2030 at 30 minutes."""
    mock_db .fetchone .return_value =membership 
    mock_db .fetchall .side_effect =([list (rules ),list (overrides ),list (busy )]if membership else [list (busy )])
    return REAL_BOOKABLE_SLOT_LABELS (1 ,gmi .date (2030 ,6 ,5 ),30 )
def test_slots_follow_the_advisors_default_hours (mock_db ,monkeypatch ):
    labels =_slots (mock_db ,monkeypatch ,membership =MEMBERSHIP_ROW ,rules =WEEKDAY_9_TO_5 )
    assert labels [0 ]=="09:00 AM"
    assert labels [-1 ]=="04:30 PM"
    assert len (labels )==16 
    executed =[call .args [0 ]for call in mock_db .execute .call_args_list ]
    assert any ("app.bypass_rls"in query for query in executed )
    _ ,identity_params =next (call .args for call in mock_db .execute .call_args_list if "identities"in call .args [0 ])
    assert identity_params ==(gmi .LEGACY_ADVISOR_ISSUER ,"1")
def test_slots_skip_booked_meetings (mock_db ,monkeypatch ):
    meeting_start =gmi .datetime (2030 ,6 ,5 ,10 ,tzinfo =gmi .BOOKING_TIME_ZONE )
    labels =_slots (mock_db ,monkeypatch ,membership =MEMBERSHIP_ROW ,rules =WEEKDAY_9_TO_5 ,busy =[(meeting_start .astimezone (gmi .UTC ),60 )],)
    assert "09:30 AM"in labels 
    assert "10:00 AM"not in labels 
    assert "10:30 AM"not in labels 
    assert "11:00 AM"in labels 
def test_slots_respect_a_vacation_day (mock_db ,monkeypatch ):
    labels =_slots (mock_db ,monkeypatch ,membership =MEMBERSHIP_ROW ,rules =WEEKDAY_9_TO_5 ,overrides =[(gmi .date (2030 ,6 ,5 ),False ,None )],)
    assert labels ==[]
def test_slots_respect_breaks (mock_db ,monkeypatch ):
    lunch =SimpleNamespace (lower =gmi .datetime (2030 ,6 ,5 ,12 ,tzinfo =gmi .BOOKING_TIME_ZONE ),upper =gmi .datetime (2030 ,6 ,5 ,13 ,tzinfo =gmi .BOOKING_TIME_ZONE ),)
    labels =_slots (mock_db ,monkeypatch ,membership =MEMBERSHIP_ROW ,rules =WEEKDAY_9_TO_5 ,overrides =[(gmi .date (2030 ,6 ,5 ),False ,lunch )],)
    assert "11:30 AM"in labels 
    assert "12:00 PM"not in labels 
    assert "12:30 PM"not in labels 
    assert "01:00 PM"in labels 
def test_advisor_without_saved_hours_gets_the_starter_hours (mock_db ,monkeypatch ):
    labels =_slots (mock_db ,monkeypatch ,membership =None )
    assert labels [0 ]=="09:00 AM"
    assert "11:30 AM"in labels 
    assert "12:00 PM"not in labels 
    assert "12:30 PM"in labels 
    assert labels [-1 ]=="04:30 PM"
def test_past_times_are_not_offered (mock_db ,monkeypatch ):
    mock_db .fetchone .return_value =MEMBERSHIP_ROW 
    mock_db .fetchall .side_effect =[WEEKDAY_9_TO_5 ,[],[]]
    assert REAL_BOOKABLE_SLOT_LABELS (1 ,gmi .date (2020 ,6 ,3 ),30 )==[]
def test_booking_a_time_that_is_not_offered_returns_409 (mock_db ,stored_creds ,mock_calendar ,monkeypatch ):
    monkeypatch .setattr (gmi ,"_bookable_slot_labels",lambda *_args :["09:00 AM"])
    mock_db .fetchone .side_effect =[CREDS_ROW ]
    response =public_client .post (f"{PREFIX }/book/1",json =BOOKING )
    assert response .status_code ==409 
    assert response .json ()=={"detail":"Time slot is unavailable."}
    mock_calendar .events .assert_not_called ()

