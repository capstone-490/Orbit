# === /home/lugia/code/soen490/orbit/backend/app/api/v2/router.py ===
from fastapi import APIRouter 
from app .api .v2 .routers import (advisors ,auth ,clients ,feature_flags ,financials ,google_meet ,meetings ,notes ,protection_needs ,public_booking ,tasks ,)
router =APIRouter ()
router .include_router (auth .router )
router .include_router (advisors .router )
router .include_router (clients .router )
router .include_router (feature_flags .router )
router .include_router (google_meet .router )
router .include_router (meetings .router )
router .include_router (notes .router )
router .include_router (public_booking .router )
router .include_router (tasks .router )
router .include_router (tasks .priority_actions_router )
router .include_router (financials .router )
router .include_router (protection_needs .router )

# === /home/lugia/code/soen490/orbit/backend/app/api/v2/routers/advisors.py ===
from __future__ import annotations 
from fastapi import APIRouter ,Depends 
from app .api .v2 .schemas .advisors import (AdvisorProfileResponse ,AdvisorProfileUpdateRequest ,)
from app .dependencies .authentication import AuthPrincipal ,get_current_principal 
from app .dependencies .uow import get_advisor_service 
from app .services .advisors import UNSET ,AdvisorService 
router =APIRouter (prefix ="/advisors",tags =["Advisors"])
from datetime import datetime 
from app .api .v2 .schemas .advisors import AdvisorBookingLinkResponse 
from app .dependencies .uow import get_clock 
@router .get ("/me",response_model =AdvisorProfileResponse )
async def get_my_advisor_profile (principal :AuthPrincipal =Depends (get_current_principal ),service :AdvisorService =Depends (get_advisor_service ),)->AdvisorProfileResponse :
    profile =await service .get_my_profile (principal )
    return AdvisorProfileResponse .model_validate (profile )
@router .get ("/me/booking-links",response_model =list [AdvisorBookingLinkResponse ])
async def list_my_booking_links (principal :AuthPrincipal =Depends (get_current_principal ),service :AdvisorService =Depends (get_advisor_service ),now :datetime =Depends (get_clock ),)->list [AdvisorBookingLinkResponse ]:
    links =await service .list_my_booking_links (principal ,now =now )
    return [AdvisorBookingLinkResponse .model_validate (link )for link in links ]
@router .patch ("/me",response_model =AdvisorProfileResponse )
async def update_my_advisor_profile (payload :AdvisorProfileUpdateRequest ,principal :AuthPrincipal =Depends (get_current_principal ),service :AdvisorService =Depends (get_advisor_service ),)->AdvisorProfileResponse :
    sent =payload .model_fields_set 
    profile =await service .update_my_profile (principal ,display_name =payload .display_name if "display_name"in sent else None ,license_number =payload .license_number if "license_number"in sent else UNSET ,jurisdictions =payload .jurisdictions if "jurisdictions"in sent else UNSET ,timezone =payload .timezone if "timezone"in sent else None ,booking_enabled =payload .booking_enabled if "booking_enabled"in sent else None ,)
    return AdvisorProfileResponse .model_validate (profile )

# === /home/lugia/code/soen490/orbit/backend/app/api/v2/routers/auth.py ===
from __future__ import annotations 
import os 
from datetime import datetime 
from fastapi import APIRouter ,Cookie ,Depends ,Query ,Response ,status 
from app .api .v2 .schemas .auth import (AdvisorRegisterRequest ,AdvisorSessionResponse ,ForgotPasswordRequest ,LoginRequest ,LoginResponse ,MessageResponse ,ResetPasswordRequest ,)
from app .core .config import settings 
from app .dependencies .authentication import (TOKEN_LIFETIME_SECONDS ,AuthPrincipal ,get_current_principal ,)
from app .dependencies .uow import get_auth_service ,get_clock 
from app .domain .exceptions import AuthenticationError 
from app .services .auth import AuthService 
router =APIRouter (prefix ="/auth",tags =["Authentication"])
GENERIC_FORGOT_MESSAGE =("If an account exists for that email, a password reset link has been sent.")
def _cookie_secure ()->bool :
    return os .environ .get ("COOKIE_SECURE","false").lower ()=="true"
def _set_v2_cookie (response :Response ,token :str )->None :
    response .set_cookie (key =settings .V2_SESSION_COOKIE_NAME ,value =token ,max_age =TOKEN_LIFETIME_SECONDS ,httponly =True ,secure =_cookie_secure (),samesite ="lax",path ="/",)
@router .post ("/register",response_model =AdvisorSessionResponse ,status_code =status .HTTP_201_CREATED ,)
async def register_advisor (payload :AdvisorRegisterRequest ,service :AuthService =Depends (get_auth_service ),)->AdvisorSessionResponse :
    record =await service .register_advisor (display_name =payload .display_name ,email =str (payload .email ),password =payload .password ,organization_name =payload .organization_name ,timezone =payload .timezone ,)
    return AdvisorSessionResponse .model_validate (record )
@router .post ("/login",response_model =LoginResponse )
async def login (payload :LoginRequest ,response :Response ,service :AuthService =Depends (get_auth_service ),)->LoginResponse :
    result =await service .login (email =str (payload .email ),password =payload .password )
    _set_v2_cookie (response ,result .access_token )
    return LoginResponse (expires_in =TOKEN_LIFETIME_SECONDS ,advisor =AdvisorSessionResponse .model_validate (result .session ),)
@router .post ("/bridge",response_model =LoginResponse )
async def bridge_v1_session (response :Response ,v1_token :str |None =Cookie (default =None ,alias =settings .V1_SESSION_COOKIE_NAME ),service :AuthService =Depends (get_auth_service ),)->LoginResponse :
    """
    Exchanges a valid, signed v1 HttpOnly session cookie for a v2 session cookie
    without user intervention. Never trusts client-supplied identifiers.
    """
    if not v1_token :
        raise AuthenticationError ("No legacy session available to bridge.")
    from app .api .v1 .auth_bridge import decode_v1_advisor_email 
    verified_email =await decode_v1_advisor_email (v1_token )
    if not verified_email :
        raise AuthenticationError ("Legacy session is invalid or expired.")
    result =await service .issue_session_for_verified_email (verified_email )
    _set_v2_cookie (response ,result .access_token )
    return LoginResponse (expires_in =TOKEN_LIFETIME_SECONDS ,advisor =AdvisorSessionResponse .model_validate (result .session ),)
@router .get ("/me",response_model =AdvisorSessionResponse )
async def current_session (principal :AuthPrincipal =Depends (get_current_principal ),service :AuthService =Depends (get_auth_service ),)->AdvisorSessionResponse :
    record =await service .get_me (principal )
    return AdvisorSessionResponse .model_validate (record )
@router .post ("/logout",response_model =MessageResponse )
async def logout (response :Response )->MessageResponse :
    response .delete_cookie (settings .V2_SESSION_COOKIE_NAME ,path ="/")
    response .delete_cookie (settings .V1_SESSION_COOKIE_NAME ,path ="/")
    return MessageResponse (message ="Signed out.")
@router .post ("/forgot-password",response_model =MessageResponse )
async def forgot_password (payload :ForgotPasswordRequest ,service :AuthService =Depends (get_auth_service ),now :datetime =Depends (get_clock ),)->MessageResponse :
    await service .forgot_password (email =str (payload .email ),now =now )
    return MessageResponse (message =GENERIC_FORGOT_MESSAGE )
@router .get ("/reset-password/validate",response_model =MessageResponse )
async def validate_reset_token (token :str =Query (...,min_length =20 ,max_length =256 ),service :AuthService =Depends (get_auth_service ),now :datetime =Depends (get_clock ),)->MessageResponse :
    await service .validate_reset_token (raw_token =token ,now =now )
    return MessageResponse (message ="Token is valid.")
@router .post ("/reset-password",response_model =MessageResponse )
async def reset_password (payload :ResetPasswordRequest ,service :AuthService =Depends (get_auth_service ),now :datetime =Depends (get_clock ),)->MessageResponse :
    await service .reset_password (raw_token =payload .token ,new_password =payload .password ,now =now )
    return MessageResponse (message ="Your password has been reset. You can now sign in.")

# === /home/lugia/code/soen490/orbit/backend/app/api/v2/routers/clients.py ===
from __future__ import annotations 
from datetime import datetime 
from uuid import UUID 
from fastapi import APIRouter ,Depends ,Query ,Response ,status 
from app .api .v2 .schemas .clients import (ClientCreateRequest ,ClientResponse ,ClientUpdateRequest ,)
from app .dependencies .authentication import AuthPrincipal ,get_current_principal 
from app .dependencies .uow import get_client_service ,get_clock 
from app .services .clients import UNSET ,ClientService 
router =APIRouter (prefix ="/clients",tags =["Clients"])
@router .get ("",response_model =list [ClientResponse ])
async def list_clients (limit :int =Query (default =50 ,ge =1 ,le =200 ),offset :int =Query (default =0 ,ge =0 ),principal :AuthPrincipal =Depends (get_current_principal ),service :ClientService =Depends (get_client_service ),)->list [ClientResponse ]:
    clients =await service .list_clients (principal ,limit =limit ,offset =offset )
    return [ClientResponse .model_validate (c )for c in clients ]
@router .get ("/{client_id}",response_model =ClientResponse )
async def get_client (client_id :UUID ,principal :AuthPrincipal =Depends (get_current_principal ),service :ClientService =Depends (get_client_service ),)->ClientResponse :
    client =await service .get_client (principal ,client_id =client_id )
    return ClientResponse .model_validate (client )
@router .post ("",response_model =ClientResponse ,status_code =status .HTTP_201_CREATED )
async def create_client (payload :ClientCreateRequest ,principal :AuthPrincipal =Depends (get_current_principal ),service :ClientService =Depends (get_client_service ),)->ClientResponse :
    client =await service .create_client (principal ,display_name =payload .display_name ,email =str (payload .email )if payload .email is not None else None ,phone =payload .phone ,address =payload .address ,date_of_birth =payload .date_of_birth ,occupation =payload .occupation ,onboarding_stage =payload .onboarding_stage ,)
    return ClientResponse .model_validate (client )
@router .patch ("/{client_id}",response_model =ClientResponse )
async def update_client (client_id :UUID ,payload :ClientUpdateRequest ,principal :AuthPrincipal =Depends (get_current_principal ),service :ClientService =Depends (get_client_service ),)->ClientResponse :
    sent =payload .model_fields_set 
    client =await service .update_client (principal ,client_id =client_id ,display_name =payload .display_name if "display_name"in sent else None ,email =(str (payload .email )if "email"in sent and payload .email else (None if "email"in sent else UNSET )),phone =payload .phone if "phone"in sent else UNSET ,address =payload .address if "address"in sent else UNSET ,date_of_birth =payload .date_of_birth if "date_of_birth"in sent else UNSET ,occupation =payload .occupation if "occupation"in sent else UNSET ,onboarding_stage =(payload .onboarding_stage if "onboarding_stage"in sent else UNSET ),last_contacted_at =(payload .last_contacted_at if "last_contacted_at"in sent else UNSET ),status =payload .status if "status"in sent else None ,)
    return ClientResponse .model_validate (client )
@router .delete ("/{client_id}",status_code =status .HTTP_204_NO_CONTENT )
async def delete_client (client_id :UUID ,principal :AuthPrincipal =Depends (get_current_principal ),service :ClientService =Depends (get_client_service ),now :datetime =Depends (get_clock ),)->Response :
    await service .delete_client (principal ,client_id =client_id ,now =now )
    return Response (status_code =status .HTTP_204_NO_CONTENT )

# === /home/lugia/code/soen490/orbit/backend/app/api/v2/routers/feature_flags.py ===
from __future__ import annotations 
import os 
import secrets 
from typing import Literal 
from fastapi import APIRouter ,Cookie ,Depends ,Request ,Response 
from app .api .v2 .schemas .base import ResponseSchema 
from app .dependencies .authentication import AuthPrincipal ,get_optional_principal 
from app .dependencies .uow import get_uow 
from app .domain .uow import AbstractUnitOfWork 
from app .services .feature_flags import FeatureFlagService 
AB_BUCKET_COOKIE_NAME ="orbit_ab_bucket"
AB_BUCKET_MAX_AGE_SECONDS =60 *60 *24 *180 
router =APIRouter (prefix ="/feature-flags",tags =["Feature Flags"])
class FeatureFlagsResponse (ResponseSchema ):
    flags :dict [str ,bool ]
    variants :dict [str ,Literal ["A","B"]]
class SingleFlagResponse (ResponseSchema ):
    name :str 
    enabled :bool 
    variant :Literal ["A","B"]
def get_feature_flag_service (uow :AbstractUnitOfWork =Depends (get_uow ),)->FeatureFlagService :
    return FeatureFlagService (uow )
def _resolve_subject_key (response :Response ,principal :AuthPrincipal |None ,bucket_cookie :str |None ,)->str :
    """
    Resolves a stable bucketing key without ever returning it in the response body.
    Authenticated users bucket by identity_id (sticky across devices);
    anonymous visitors receive an opaque HttpOnly bucketing cookie.
    """
    if principal is not None :
        return f"identity:{principal .identity_id }"
    bucket_id =bucket_cookie 
    if not bucket_id :
        bucket_id =secrets .token_urlsafe (16 )
        response .set_cookie (key =AB_BUCKET_COOKIE_NAME ,value =bucket_id ,max_age =AB_BUCKET_MAX_AGE_SECONDS ,httponly =True ,secure =os .environ .get ("COOKIE_SECURE","false").lower ()=="true",samesite ="lax",path ="/",)
    return f"anon:{bucket_id }"
@router .get ("",response_model =FeatureFlagsResponse )
async def list_flags (response :Response ,principal :AuthPrincipal |None =Depends (get_optional_principal ),bucket_cookie :str |None =Cookie (default =None ,alias =AB_BUCKET_COOKIE_NAME ),service :FeatureFlagService =Depends (get_feature_flag_service ),)->FeatureFlagsResponse :
    response .headers ["Cache-Control"]="private, no-store"
    subject_key =_resolve_subject_key (response ,principal ,bucket_cookie )
    evaluated =await service .evaluate_all (subject_key =subject_key ,organization_id =principal .organization_id if principal else None ,identity_id =principal .identity_id if principal else None ,)
    return FeatureFlagsResponse (flags ={name :ev .enabled for name ,ev in evaluated .items ()},variants ={name :ev .variant for name ,ev in evaluated .items ()},)
@router .get ("/{name}",response_model =SingleFlagResponse )
async def get_flag (name :str ,request :Request ,response :Response ,principal :AuthPrincipal |None =Depends (get_optional_principal ),bucket_cookie :str |None =Cookie (default =None ,alias =AB_BUCKET_COOKIE_NAME ),service :FeatureFlagService =Depends (get_feature_flag_service ),)->SingleFlagResponse :
    response .headers ["Cache-Control"]="private, no-store"
    subject_key =_resolve_subject_key (response ,principal ,bucket_cookie )
    ev =await service .evaluate (name ,subject_key =subject_key ,organization_id =principal .organization_id if principal else None ,identity_id =principal .identity_id if principal else None ,)
    request .state .ab_variant =ev .variant 
    return SingleFlagResponse (name =ev .name ,enabled =ev .enabled ,variant =ev .variant )

# === /home/lugia/code/soen490/orbit/backend/app/api/v2/routers/financials.py ===
from __future__ import annotations 
from datetime import datetime 
from uuid import UUID 
from fastapi import APIRouter ,Depends ,Query ,Response ,status 
from app .api .v2 .schemas .financials import (ActionableIssueResponse ,FinancialSnapshotCreateRequest ,FinancialSnapshotDetailResponse ,FinancialSnapshotMetadataResponse ,FinancialSnapshotReplaceRequest ,FinancialSummaryResponse ,FinancialSummaryUpsertRequest ,)
from app .dependencies .authentication import AuthPrincipal ,get_current_principal 
from app .dependencies .uow import get_clock ,get_financial_snapshot_service 
from app .services .financial_snapshots import UNSET ,FinancialSnapshotService 
router =APIRouter (prefix ="/clients/{client_id}",tags =["Client Financials"])
@router .get ("/financial-summary",response_model =FinancialSummaryResponse |None )
async def get_client_financial_summary (client_id :UUID ,principal :AuthPrincipal =Depends (get_current_principal ),service :FinancialSnapshotService =Depends (get_financial_snapshot_service ),)->FinancialSummaryResponse |None :
    summary =await service .get_summary (principal ,client_id =client_id )
    return FinancialSummaryResponse .model_validate (summary )if summary else None 
@router .put ("/financial-summary",response_model =FinancialSummaryResponse )
async def upsert_client_financial_summary (client_id :UUID ,payload :FinancialSummaryUpsertRequest ,principal :AuthPrincipal =Depends (get_current_principal ),service :FinancialSnapshotService =Depends (get_financial_snapshot_service ),)->FinancialSummaryResponse :
    sent =payload .model_fields_set 
    summary =await service .upsert_summary (principal ,client_id =client_id ,annual_income =payload .annual_income if "annual_income"in sent else UNSET ,risk_tolerance =payload .risk_tolerance if "risk_tolerance"in sent else UNSET ,target_retirement_age =(payload .target_retirement_age if "target_retirement_age"in sent else UNSET ),)
    return FinancialSummaryResponse .model_validate (summary )
@router .get ("/financial-snapshots",response_model =list [FinancialSnapshotMetadataResponse ],)
async def list_client_financial_snapshots (client_id :UUID ,limit :int =Query (default =50 ,ge =1 ,le =200 ),offset :int =Query (default =0 ,ge =0 ),principal :AuthPrincipal =Depends (get_current_principal ),service :FinancialSnapshotService =Depends (get_financial_snapshot_service ),)->list [FinancialSnapshotMetadataResponse ]:
    snapshots =await service .list_snapshots (principal ,client_id =client_id ,limit =limit ,offset =offset )
    return [FinancialSnapshotMetadataResponse .model_validate (s )for s in snapshots ]
@router .post ("/financial-snapshots",response_model =FinancialSnapshotDetailResponse ,status_code =status .HTTP_201_CREATED ,)
async def create_client_financial_snapshot (client_id :UUID ,payload :FinancialSnapshotCreateRequest ,principal :AuthPrincipal =Depends (get_current_principal ),service :FinancialSnapshotService =Depends (get_financial_snapshot_service ),now :datetime =Depends (get_clock ),)->FinancialSnapshotDetailResponse :
    data =await service .create_draft_snapshot (principal ,client_id =client_id ,as_of_date =payload .as_of_date ,label =payload .label ,annual_income =payload .annual_income ,risk_tolerance =payload .risk_tolerance ,target_retirement_age =payload .target_retirement_age ,clone_from_latest =payload .clone_from_latest ,expenses_input =([(e .description ,e .amount ,e .frequency )for e in payload .expenses ]if payload .expenses is not None else None ),incomes_input =([(i .description ,i .amount ,i .frequency )for i in payload .incomes ]if payload .incomes is not None else None ),assets_input =([(a .description ,a .value )for a in payload .assets ]if payload .assets is not None else None ),debts_input =([(d .description ,d .balance ,d .interest_rate )for d in payload .debts ]if payload .debts is not None else None ),now =now ,)
    return FinancialSnapshotDetailResponse .model_validate (data )
@router .get ("/financial-snapshots/latest",response_model =FinancialSnapshotDetailResponse ,)
async def get_latest_client_financial_snapshot (client_id :UUID ,principal :AuthPrincipal =Depends (get_current_principal ),service :FinancialSnapshotService =Depends (get_financial_snapshot_service ),)->FinancialSnapshotDetailResponse :
    data =await service .get_latest_snapshot (principal ,client_id =client_id )
    return FinancialSnapshotDetailResponse .model_validate (data )
@router .get ("/financial-snapshots/{snapshot_id}",response_model =FinancialSnapshotDetailResponse ,)
async def get_client_financial_snapshot (client_id :UUID ,snapshot_id :UUID ,principal :AuthPrincipal =Depends (get_current_principal ),service :FinancialSnapshotService =Depends (get_financial_snapshot_service ),)->FinancialSnapshotDetailResponse :
    data =await service .get_snapshot (principal ,client_id =client_id ,snapshot_id =snapshot_id )
    return FinancialSnapshotDetailResponse .model_validate (data )
@router .put ("/financial-snapshots/{snapshot_id}",response_model =FinancialSnapshotDetailResponse ,)
async def replace_client_financial_snapshot (client_id :UUID ,snapshot_id :UUID ,payload :FinancialSnapshotReplaceRequest ,principal :AuthPrincipal =Depends (get_current_principal ),service :FinancialSnapshotService =Depends (get_financial_snapshot_service ),now :datetime =Depends (get_clock ),)->FinancialSnapshotDetailResponse :
    sent =payload .model_fields_set 
    data =await service .replace_draft_snapshot (principal ,client_id =client_id ,snapshot_id =snapshot_id ,as_of_date =payload .as_of_date if "as_of_date"in sent else None ,label =payload .label if "label"in sent else UNSET ,annual_income =payload .annual_income if "annual_income"in sent else UNSET ,risk_tolerance =payload .risk_tolerance if "risk_tolerance"in sent else UNSET ,target_retirement_age =(payload .target_retirement_age if "target_retirement_age"in sent else UNSET ),expenses_input =[(e .description ,e .amount ,e .frequency )for e in payload .expenses ],incomes_input =[(i .description ,i .amount ,i .frequency )for i in payload .incomes ],assets_input =[(a .description ,a .value )for a in payload .assets ],debts_input =[(d .description ,d .balance ,d .interest_rate )for d in payload .debts ],now =now ,)
    return FinancialSnapshotDetailResponse .model_validate (data )
@router .post ("/financial-snapshots/{snapshot_id}/finalize",response_model =FinancialSnapshotDetailResponse ,)
async def finalize_client_financial_snapshot (client_id :UUID ,snapshot_id :UUID ,principal :AuthPrincipal =Depends (get_current_principal ),service :FinancialSnapshotService =Depends (get_financial_snapshot_service ),now :datetime =Depends (get_clock ),)->FinancialSnapshotDetailResponse :
    data =await service .finalize_snapshot (principal ,client_id =client_id ,snapshot_id =snapshot_id ,now =now )
    return FinancialSnapshotDetailResponse .model_validate (data )
@router .delete ("/financial-snapshots/{snapshot_id}",status_code =status .HTTP_204_NO_CONTENT ,)
async def delete_client_financial_snapshot (client_id :UUID ,snapshot_id :UUID ,principal :AuthPrincipal =Depends (get_current_principal ),service :FinancialSnapshotService =Depends (get_financial_snapshot_service ),now :datetime =Depends (get_clock ),)->Response :
    await service .delete_snapshot (principal ,client_id =client_id ,snapshot_id =snapshot_id ,now =now )
    return Response (status_code =status .HTTP_204_NO_CONTENT )
@router .get ("/actionable-issues",response_model =list [ActionableIssueResponse ])
async def get_client_actionable_issues (client_id :UUID ,snapshot_id :UUID |None =Query (default =None ,description ="Optional historical snapshot ID; defaults to the client's latest snapshot.",),principal :AuthPrincipal =Depends (get_current_principal ),service :FinancialSnapshotService =Depends (get_financial_snapshot_service ),)->list [dict ]:
    return await service .get_actionable_issues (principal ,client_id =client_id ,snapshot_id =snapshot_id )

# === /home/lugia/code/soen490/orbit/backend/app/api/v2/routers/google_meet.py ===
from __future__ import annotations 
import hmac 
import os 
from fastapi import APIRouter ,Cookie ,Depends ,HTTPException ,Response ,status 
from fastapi .responses import RedirectResponse 
from app .api .versions import APIVersion ,api_prefix 
from app .core .config import settings 
from app .dependencies .authentication import AuthPrincipal ,get_current_principal 
from app .dependencies .uow import get_google_meet_service 
from app .services .google_meet import GoogleMeetService 
OAUTH_STATE_COOKIE ="google_oauth_state"
OAUTH_STATE_MAX_AGE =600 
router =APIRouter (prefix ="/integrations/google",tags =["Google Meet Integration"],)
def _cookie_path ()->str :
    return f"{api_prefix (APIVersion .V2 )}{router .prefix }"
def _callback_uri ()->str :
    return f"{settings .api_url (APIVersion .V2 )}{router .url_path_for ('google_oauth2callback')}"
@router .get ("/authorize")
async def google_authorize (_principal :AuthPrincipal =Depends (get_current_principal ),service :GoogleMeetService =Depends (get_google_meet_service ),)->RedirectResponse :
    auth_url ,state ,code_verifier =service .build_authorization_url (redirect_uri =_callback_uri ())
    response =RedirectResponse (auth_url )
    response .set_cookie (key =OAUTH_STATE_COOKIE ,value =f"{state }:{code_verifier }",max_age =OAUTH_STATE_MAX_AGE ,httponly =True ,secure =os .environ .get ("COOKIE_SECURE","false").lower ()=="true",samesite ="lax",path =_cookie_path (),)
    return response 
@router .get ("/oauth2callback",name ="google_oauth2callback")
async def google_oauth2callback (code :str |None =None ,state :str |None =None ,error :str |None =None ,oauth_state :str =Cookie (default ="",alias =OAUTH_STATE_COOKIE ),principal :AuthPrincipal =Depends (get_current_principal ),service :GoogleMeetService =Depends (get_google_meet_service ),)->RedirectResponse :
    stored_state ,_ ,code_verifier =oauth_state .partition (":")
    if error =="access_denied":
        raise HTTPException (status_code =403 ,detail ="Google authorization denied.")
    if error :
        raise HTTPException (status_code =400 ,detail ="Google authorization failed.")
    if (not code or not state or not stored_state or not hmac .compare_digest (state ,stored_state )):
        raise HTTPException (status_code =400 ,detail ="Invalid OAuth state.")
    await service .complete_oauth_callback (principal ,code =code ,state =state ,code_verifier =code_verifier ,redirect_uri =_callback_uri (),)
    response =RedirectResponse (f"{api_prefix (APIVersion .V2 )}{router .url_path_for ('google_authorized')}",status_code =303 ,)
    response .delete_cookie (OAUTH_STATE_COOKIE ,path =_cookie_path ())
    return response 
@router .get ("/authorized",name ="google_authorized")
async def google_authorized (_principal :AuthPrincipal =Depends (get_current_principal ),)->dict [str ,str ]:
    return {"message":"Google authorization has been given."}
@router .get ("/status")
async def google_connection_status (principal :AuthPrincipal =Depends (get_current_principal ),service :GoogleMeetService =Depends (get_google_meet_service ),)->dict [str ,object ]:
    st =await service .get_status (principal )
    return {"connected":st .connected ,"status":st .status .value if st .status else None ,"has_calendar":st .has_calendar ,}
@router .post ("/spaces",status_code =status .HTTP_201_CREATED )
async def create_google_meet_space (principal :AuthPrincipal =Depends (get_current_principal ),service :GoogleMeetService =Depends (get_google_meet_service ),)->dict [str ,str |None ]:
    space =await service .create_space (principal )
    return {"name":space .name ,"meeting_uri":space .meeting_uri ,"meeting_code":space .meeting_code ,}
@router .delete ("",status_code =status .HTTP_204_NO_CONTENT )
async def disconnect_google (principal :AuthPrincipal =Depends (get_current_principal ),service :GoogleMeetService =Depends (get_google_meet_service ),)->Response :
    await service .disconnect (principal )
    return Response (status_code =status .HTTP_204_NO_CONTENT )

# === /home/lugia/code/soen490/orbit/backend/app/api/v2/routers/meetings.py ===
from __future__ import annotations 
from datetime import datetime 
from uuid import UUID 
from fastapi import APIRouter ,Depends ,Query ,Response ,status 
from app .api .v2 .schemas .meetings import (MeetingCreateRequest ,MeetingListItemResponse ,MeetingRescheduleRequest ,MeetingResponse ,MeetingStatusUpdateRequest ,)
from app .api .v2 .schemas .notes import NoteResponse 
from app .dependencies .authentication import AuthPrincipal ,get_current_principal 
from app .dependencies .uow import get_clock ,get_meeting_service 
from app .domain .enums import MeetingCompletionStatus 
from app .domain .structs import TimeWindow 
from app .services .meetings import MeetingService 
router =APIRouter (prefix ="/meetings",tags =["Meetings"])
@router .get ("",response_model =list [MeetingListItemResponse ])
async def list_meetings (client_id :UUID |None =None ,completion_status :MeetingCompletionStatus |None =None ,limit :int =Query (default =50 ,ge =1 ,le =200 ),offset :int =Query (default =0 ,ge =0 ),principal :AuthPrincipal =Depends (get_current_principal ),service :MeetingService =Depends (get_meeting_service ),)->list [MeetingListItemResponse ]:
    items =await service .list_meetings (principal ,client_id =client_id ,completion_status =completion_status ,limit =limit ,offset =offset ,)
    return [MeetingListItemResponse (**MeetingResponse .model_validate (item .meeting ).model_dump (),client_display_name =item .client_display_name ,client_onboarding_stage =item .client_onboarding_stage ,)for item in items ]
@router .post ("",response_model =MeetingResponse ,status_code =status .HTTP_201_CREATED )
async def create_meeting (payload :MeetingCreateRequest ,principal :AuthPrincipal =Depends (get_current_principal ),service :MeetingService =Depends (get_meeting_service ),)->MeetingResponse :
    meeting =await service .create_meeting (principal ,title =payload .title ,scheduled_window =TimeWindow (payload .start_at ,payload .end_at ),client_id =payload .client_id ,meeting_mode =payload .meeting_mode ,category =payload .category ,agenda =payload .agenda ,location_or_platform =payload .location_or_platform ,is_busy =payload .is_busy ,create_google_meet =payload .create_google_meet ,)
    return MeetingResponse .model_validate (meeting )
@router .get ("/{meeting_id}",response_model =MeetingResponse )
async def get_meeting (meeting_id :UUID ,principal :AuthPrincipal =Depends (get_current_principal ),service :MeetingService =Depends (get_meeting_service ),)->MeetingResponse :
    meeting =await service .get_meeting (principal ,meeting_id =meeting_id )
    return MeetingResponse .model_validate (meeting )
@router .get ("/{meeting_id}/briefing-notes",response_model =list [NoteResponse ])
async def get_meeting_briefing_notes (meeting_id :UUID ,principal :AuthPrincipal =Depends (get_current_principal ),service :MeetingService =Depends (get_meeting_service ),)->list [NoteResponse ]:
    notes =await service .get_briefing_notes (principal ,meeting_id =meeting_id )
    return [NoteResponse .model_validate (n )for n in notes ]
@router .patch ("/{meeting_id}/reschedule",response_model =MeetingResponse )
async def reschedule_meeting (meeting_id :UUID ,payload :MeetingRescheduleRequest ,principal :AuthPrincipal =Depends (get_current_principal ),service :MeetingService =Depends (get_meeting_service ),now :datetime =Depends (get_clock ),)->MeetingResponse :
    meeting =await service .reschedule_meeting (principal ,meeting_id =meeting_id ,new_window =TimeWindow (payload .start_at ,payload .end_at ),now =now ,)
    return MeetingResponse .model_validate (meeting )
@router .patch ("/{meeting_id}/status",response_model =MeetingResponse )
async def update_meeting_status (meeting_id :UUID ,payload :MeetingStatusUpdateRequest ,principal :AuthPrincipal =Depends (get_current_principal ),service :MeetingService =Depends (get_meeting_service ),now :datetime =Depends (get_clock ),)->MeetingResponse :
    meeting =await service .update_completion_status (principal ,meeting_id =meeting_id ,completion_status =payload .completion_status ,now =now ,)
    return MeetingResponse .model_validate (meeting )
@router .delete ("/{meeting_id}",status_code =status .HTTP_204_NO_CONTENT )
async def delete_meeting (meeting_id :UUID ,principal :AuthPrincipal =Depends (get_current_principal ),service :MeetingService =Depends (get_meeting_service ),now :datetime =Depends (get_clock ),)->Response :
    await service .delete_meeting (principal ,meeting_id =meeting_id ,now =now )
    return Response (status_code =status .HTTP_204_NO_CONTENT )

# === /home/lugia/code/soen490/orbit/backend/app/api/v2/routers/notes.py ===
from __future__ import annotations 
from datetime import datetime 
from uuid import UUID 
from fastapi import APIRouter ,Depends ,Query ,Response ,status 
from app .api .v2 .schemas .notes import NoteCreateRequest ,NoteResponse ,NoteUpdateRequest 
from app .dependencies .authentication import AuthPrincipal ,get_current_principal 
from app .dependencies .uow import get_clock ,get_note_service 
from app .services .notes import NoteService 
router =APIRouter (tags =["Notes"])
@router .get ("/clients/{client_id}/notes",response_model =list [NoteResponse ])
async def list_client_notes (client_id :UUID ,limit :int =Query (default =50 ,ge =1 ,le =200 ),offset :int =Query (default =0 ,ge =0 ),principal :AuthPrincipal =Depends (get_current_principal ),service :NoteService =Depends (get_note_service ),)->list [NoteResponse ]:
    notes =await service .list_client_notes (principal ,client_id =client_id ,limit =limit ,offset =offset )
    return [NoteResponse .model_validate (n )for n in notes ]
@router .post ("/clients/{client_id}/notes",response_model =NoteResponse ,status_code =status .HTTP_201_CREATED ,)
async def create_client_note (client_id :UUID ,payload :NoteCreateRequest ,principal :AuthPrincipal =Depends (get_current_principal ),service :NoteService =Depends (get_note_service ),)->NoteResponse :
    note =await service .create_note (principal ,client_id =client_id ,title =payload .title ,content =payload .content ,)
    return NoteResponse .model_validate (note )
@router .get ("/notes/{note_id}",response_model =NoteResponse )
async def get_note (note_id :UUID ,principal :AuthPrincipal =Depends (get_current_principal ),service :NoteService =Depends (get_note_service ),)->NoteResponse :
    note =await service .get_note (principal ,note_id =note_id )
    return NoteResponse .model_validate (note )
@router .patch ("/notes/{note_id}",response_model =NoteResponse )
async def update_note (note_id :UUID ,payload :NoteUpdateRequest ,principal :AuthPrincipal =Depends (get_current_principal ),service :NoteService =Depends (get_note_service ),now :datetime =Depends (get_clock ),)->NoteResponse :
    sent =payload .model_fields_set 
    note =await service .update_note (principal ,note_id =note_id ,title =payload .title if "title"in sent else None ,content =payload .content if "content"in sent else None ,now =now ,)
    return NoteResponse .model_validate (note )
@router .delete ("/notes/{note_id}",status_code =status .HTTP_204_NO_CONTENT )
async def delete_note (note_id :UUID ,principal :AuthPrincipal =Depends (get_current_principal ),service :NoteService =Depends (get_note_service ),now :datetime =Depends (get_clock ),)->Response :
    await service .delete_note (principal ,note_id =note_id ,now =now )
    return Response (status_code =status .HTTP_204_NO_CONTENT )

# === /home/lugia/code/soen490/orbit/backend/app/api/v2/routers/protection_needs.py ===
from __future__ import annotations 
from datetime import datetime 
from uuid import UUID 
from fastapi import APIRouter ,Depends ,Response ,status 
from app .api .v2 .schemas .protection_needs import (ProtectionNeedResponse ,ProtectionNeedsCreateRequest ,ProtectionNeedUpdateRequest ,)
from app .dependencies .authentication import AuthPrincipal ,get_current_principal 
from app .dependencies .uow import get_clock ,get_protection_need_service 
from app .services .protection_needs import ProtectionNeedService 
router =APIRouter (prefix ="/clients/{client_id}/protection-needs",tags =["Protection Needs"],)
@router .get ("",response_model =list [ProtectionNeedResponse ])
async def list_client_protection_needs (client_id :UUID ,principal :AuthPrincipal =Depends (get_current_principal ),service :ProtectionNeedService =Depends (get_protection_need_service ),)->list [ProtectionNeedResponse ]:
    needs =await service .list_for_client (principal ,client_id =client_id )
    return [ProtectionNeedResponse .model_validate (n )for n in needs ]
@router .post ("",response_model =list [ProtectionNeedResponse ],status_code =status .HTTP_201_CREATED ,)
async def create_client_protection_needs (client_id :UUID ,payload :ProtectionNeedsCreateRequest ,principal :AuthPrincipal =Depends (get_current_principal ),service :ProtectionNeedService =Depends (get_protection_need_service ),)->list [ProtectionNeedResponse ]:
    needs =await service .create_many (principal ,client_id =client_id ,items =[(item .need_type ,item .amount ,item .is_secured )for item in payload .protection_needs ],)
    return [ProtectionNeedResponse .model_validate (n )for n in needs ]
@router .patch ("/{need_id}",response_model =ProtectionNeedResponse )
async def update_client_protection_need (client_id :UUID ,need_id :UUID ,payload :ProtectionNeedUpdateRequest ,principal :AuthPrincipal =Depends (get_current_principal ),service :ProtectionNeedService =Depends (get_protection_need_service ),)->ProtectionNeedResponse :
    sent =payload .model_fields_set 
    need =await service .update_need (principal ,client_id =client_id ,need_id =need_id ,need_type =payload .need_type if "need_type"in sent else None ,amount =payload .amount if "amount"in sent else None ,is_secured =payload .is_secured if "is_secured"in sent else None ,)
    return ProtectionNeedResponse .model_validate (need )
@router .delete ("/{need_id}",status_code =status .HTTP_204_NO_CONTENT )
async def delete_client_protection_need (client_id :UUID ,need_id :UUID ,principal :AuthPrincipal =Depends (get_current_principal ),service :ProtectionNeedService =Depends (get_protection_need_service ),now :datetime =Depends (get_clock ),)->Response :
    await service .delete_need (principal ,client_id =client_id ,need_id =need_id ,now =now )
    return Response (status_code =status .HTTP_204_NO_CONTENT )

# === /home/lugia/code/soen490/orbit/backend/app/api/v2/routers/public_booking.py ===
from __future__ import annotations 
from datetime import date ,datetime 
from typing import Annotated 
from uuid import UUID 
from fastapi import APIRouter ,Depends ,Query ,status 
from app .api .v2 .schemas .base import validate_iana_timezone 
from app .api .v2 .schemas .public_booking import (AcquireSlotHoldRequest ,BookingStatusResponse ,CancelBookingRequest ,ConfirmBookingRequest ,ConfirmedBookingResponse ,MonthlyAvailabilityResponse ,RescheduleBookingRequest ,SlotHoldResponse ,WeeklyAvailabilityResponse ,)
from app .dependencies .uow import get_clock ,get_public_booking_service 
from app .domain .exceptions import InvalidSlotSelectionError 
from app .domain .structs import TimeWindow 
from app .services .public_booking import PublicBookingService 
router =APIRouter (prefix ="/public/booking-links",tags =["Public Client Booking"])
@router .get ("/{public_token}/availability/weekly",response_model =WeeklyAvailabilityResponse ,)
async def get_weekly_availability (public_token :str ,start_date :Annotated [date ,Query (description ="Start date of the weekly view (YYYY-MM-DD)"),],end_date :Annotated [date ,Query (description ="End date of the weekly view (YYYY-MM-DD)"),],service :Annotated [PublicBookingService ,Depends (get_public_booking_service ),],now :Annotated [datetime ,Depends (get_clock )],)->WeeklyAvailabilityResponse :
    result =await service .get_weekly_availability (public_token =public_token ,start_date =start_date ,end_date =end_date ,now =now ,)
    return WeeklyAvailabilityResponse .model_validate (result )
@router .get ("/{public_token}/availability/monthly",response_model =MonthlyAvailabilityResponse ,)
async def get_monthly_availability (public_token :str ,year :int =Query (...,ge =2025 ,le =2100 ),month :int =Query (...,ge =1 ,le =12 ),viewer_timezone :str =Query (default ="UTC"),service :PublicBookingService =Depends (get_public_booking_service ),now :datetime =Depends (get_clock ),)->MonthlyAvailabilityResponse :
    try :
        validate_iana_timezone (viewer_timezone )
    except ValueError as exc :
        raise InvalidSlotSelectionError (str (exc ))from exc 
    result =await service .get_monthly_availability (public_token =public_token ,year =year ,month =month ,viewer_timezone =viewer_timezone ,now =now ,)
    return MonthlyAvailabilityResponse .model_validate (result )
@router .post ("/{public_token}/holds",response_model =SlotHoldResponse ,status_code =status .HTTP_201_CREATED ,)
async def acquire_slot_hold (public_token :str ,payload :AcquireSlotHoldRequest ,service :PublicBookingService =Depends (get_public_booking_service ),now :datetime =Depends (get_clock ),)->SlotHoldResponse :
    booking =await service .acquire_slot_hold (public_token =public_token ,slot_window =TimeWindow (payload .start_at ,payload .end_at ),prospect_timezone =payload .prospect_timezone ,idempotency_key =payload .idempotency_key ,now =now ,)
    return SlotHoldResponse .model_validate (booking )
@router .post ("/{public_token}/bookings/{booking_id}/confirm",response_model =ConfirmedBookingResponse ,)
async def confirm_booking (public_token :str ,booking_id :UUID ,payload :ConfirmBookingRequest ,service :PublicBookingService =Depends (get_public_booking_service ),now :datetime =Depends (get_clock ),)->ConfirmedBookingResponse :
    result =await service .confirm_booking (public_token =public_token ,booking_id =booking_id ,email =str (payload .email ),full_name =payload .full_name ,phone =payload .phone ,company_name =payload .company_name ,meeting_topic =payload .meeting_topic ,prospect_notes =payload .prospect_notes ,now =now ,)
    return ConfirmedBookingResponse .model_validate (result )
@router .post ("/{public_token}/reschedule",response_model =BookingStatusResponse ,)
async def reschedule_booking (public_token :str ,payload :RescheduleBookingRequest ,service :PublicBookingService =Depends (get_public_booking_service ),now :datetime =Depends (get_clock ),)->BookingStatusResponse :
    booking =await service .reschedule_booking (public_token =public_token ,raw_cancel_token =payload .cancel_token ,new_slot_window =TimeWindow (payload .start_at ,payload .end_at ),now =now ,)
    return BookingStatusResponse .model_validate (booking )
@router .post ("/cancel",response_model =BookingStatusResponse ,)
async def cancel_booking (payload :CancelBookingRequest ,service :PublicBookingService =Depends (get_public_booking_service ),now :datetime =Depends (get_clock ),)->BookingStatusResponse :
    booking =await service .cancel_booking (raw_cancel_token =payload .cancel_token ,reason =payload .reason ,now =now ,)
    return BookingStatusResponse .model_validate (booking )

# === /home/lugia/code/soen490/orbit/backend/app/api/v2/routers/tasks.py ===
from __future__ import annotations 
from datetime import datetime 
from uuid import UUID 
from fastapi import APIRouter ,Depends ,Query ,Response ,status 
from app .api .v2 .schemas .base import validate_iana_timezone 
from app .api .v2 .schemas .tasks import (PriorityActionItemResponse ,PriorityActionsListResponse ,TaskCreateRequest ,TaskResponse ,TaskUpdateRequest ,)
from app .dependencies .authentication import AuthPrincipal ,get_current_principal 
from app .dependencies .uow import get_clock ,get_task_service 
from app .domain .entities import Task 
from app .domain .enums import TaskCategory ,TaskPriority ,TaskStatus ,TaskType 
from app .domain .exceptions import ValidationDomainError 
from app .services .sla_cal import (URGENCY_COLOR ,compute_urgency ,force_timezone_on_DB_return ,get_timezone ,)
from app .services .tasks import UNSET ,TaskService 
router =APIRouter (prefix ="/tasks",tags =["Tasks"])
priority_actions_router =APIRouter (prefix ="/priority-actions",tags =["Priority Actions"])
def _serialize_task (task :Task ,*,tz_name :str ,now :datetime ,client_display_name :str |None =None ,client_last_contacted_at :datetime |None =None ,)->TaskResponse :
    tz =get_timezone (tz_name )
    urgency =compute_urgency (status =task .task_status .value ,due_date =task .due_at ,tz =tz ,now =now ,)
    return TaskResponse (id =task .id ,client_id =task .client_id ,meeting_id =task .meeting_id ,advisor_membership_id =task .advisor_membership_id ,task_type =task .task_type ,category =task .category ,title =task .title ,description =task .description ,priority =task .priority ,onboarding_stage =task .onboarding_stage ,due_at =(force_timezone_on_DB_return (task .due_at ,tz )if task .due_at is not None else None ),task_status =task .task_status ,completed_at =task .completed_at ,version =task .version ,created_at =task .created_at ,updated_at =task .updated_at ,client_display_name =client_display_name ,client_last_contacted_at =(force_timezone_on_DB_return (client_last_contacted_at ,tz )if client_last_contacted_at is not None else None ),urgency_state =urgency ,urgency_color =URGENCY_COLOR [urgency ],)
def _validated_tz (tz_name :str )->str :
    try :
        return validate_iana_timezone (tz_name )
    except ValueError as exc :
        raise ValidationDomainError (str (exc ))from exc 
@router .get ("",response_model =list [TaskResponse ])
async def list_tasks (client_id :UUID |None =None ,task_type :TaskType |None =None ,category :TaskCategory |None =None ,task_status :TaskStatus |None =None ,priority :TaskPriority |None =None ,user_timezone :str =Query (default ="UTC"),limit :int =Query (default =50 ,ge =1 ,le =200 ),offset :int =Query (default =0 ,ge =0 ),principal :AuthPrincipal =Depends (get_current_principal ),service :TaskService =Depends (get_task_service ),now :datetime =Depends (get_clock ),)->list [TaskResponse ]:
    tz_name =_validated_tz (user_timezone )
    items =await service .list_tasks (principal ,client_id =client_id ,task_type =task_type ,category =category ,task_status =task_status ,priority =priority ,limit =limit ,offset =offset ,)
    return [_serialize_task (item .task ,tz_name =tz_name ,now =now ,client_display_name =item .client_display_name ,client_last_contacted_at =item .client_last_contacted_at ,)for item in items ]
@router .post ("",response_model =TaskResponse ,status_code =status .HTTP_201_CREATED )
async def create_task (payload :TaskCreateRequest ,user_timezone :str =Query (default ="UTC"),principal :AuthPrincipal =Depends (get_current_principal ),service :TaskService =Depends (get_task_service ),now :datetime =Depends (get_clock ),)->TaskResponse :
    tz_name =_validated_tz (user_timezone )
    task =await service .create_task (principal ,title =payload .title ,task_type =payload .task_type ,category =payload .category ,description =payload .description ,client_id =payload .client_id ,meeting_id =payload .meeting_id ,priority =payload .priority ,onboarding_stage =payload .onboarding_stage ,due_at =payload .due_at ,task_status =payload .task_status ,last_contacted_at =payload .last_contacted_at ,now =now ,)
    return _serialize_task (task ,tz_name =tz_name ,now =now )
@router .get ("/{task_id}",response_model =TaskResponse )
async def get_task (task_id :UUID ,user_timezone :str =Query (default ="UTC"),principal :AuthPrincipal =Depends (get_current_principal ),service :TaskService =Depends (get_task_service ),now :datetime =Depends (get_clock ),)->TaskResponse :
    tz_name =_validated_tz (user_timezone )
    task =await service .get_task (principal ,task_id =task_id )
    return _serialize_task (task ,tz_name =tz_name ,now =now )
@router .patch ("/{task_id}",response_model =TaskResponse )
async def update_task (task_id :UUID ,payload :TaskUpdateRequest ,user_timezone :str =Query (default ="UTC"),principal :AuthPrincipal =Depends (get_current_principal ),service :TaskService =Depends (get_task_service ),now :datetime =Depends (get_clock ),)->TaskResponse :
    tz_name =_validated_tz (user_timezone )
    sent =payload .model_fields_set 
    task =await service .update_task (principal ,task_id =task_id ,title =payload .title if "title"in sent else None ,category =payload .category if "category"in sent else None ,description =payload .description if "description"in sent else UNSET ,priority =payload .priority if "priority"in sent else None ,onboarding_stage =(payload .onboarding_stage if "onboarding_stage"in sent else UNSET ),due_at =payload .due_at if "due_at"in sent else UNSET ,task_status =payload .task_status if "task_status"in sent else None ,expected_version =payload .expected_version ,now =now ,)
    return _serialize_task (task ,tz_name =tz_name ,now =now )
@router .delete ("/{task_id}",status_code =status .HTTP_204_NO_CONTENT )
async def delete_task (task_id :UUID ,principal :AuthPrincipal =Depends (get_current_principal ),service :TaskService =Depends (get_task_service ),now :datetime =Depends (get_clock ),)->Response :
    await service .delete_task (principal ,task_id =task_id ,now =now )
    return Response (status_code =status .HTTP_204_NO_CONTENT )
@priority_actions_router .get ("",response_model =PriorityActionsListResponse )
async def list_priority_actions (limit :int =Query (default =5 ,ge =1 ,le =50 ),user_timezone :str |None =Query (default =None ),principal :AuthPrincipal =Depends (get_current_principal ),service :TaskService =Depends (get_task_service ),now :datetime =Depends (get_clock ),)->PriorityActionsListResponse :
    tz_name =_validated_tz (user_timezone )if user_timezone is not None else None 
    actions =await service .list_priority_actions (principal ,now =now ,user_timezone =tz_name )
    return PriorityActionsListResponse (items =[PriorityActionItemResponse .model_validate (a )for a in actions [:limit ]],total =len (actions ),)
@priority_actions_router .get ("/suggestions")
async def list_priority_action_suggestions (user_timezone :str |None =Query (default =None ),principal :AuthPrincipal =Depends (get_current_principal ),service :TaskService =Depends (get_task_service ),now :datetime =Depends (get_clock ),)->dict :
    tz_name =_validated_tz (user_timezone )if user_timezone is not None else None 
    return await service .get_priority_action_suggestions (principal ,now =now ,user_timezone =tz_name )

# === /home/lugia/code/soen490/orbit/backend/app/api/v2/schemas/advisors.py ===
from __future__ import annotations 
from datetime import datetime 
from uuid import UUID 
from pydantic import Field ,field_validator 
from app .api .v2 .schemas .base import (RequestSchema ,ResponseSchema ,validate_iana_timezone ,)
class AdvisorProfileUpdateRequest (RequestSchema ):
    display_name :str |None =Field (default =None ,min_length =1 ,max_length =120 )
    license_number :str |None =Field (default =None ,max_length =80 )
    jurisdictions :list [str ]|None =None 
    timezone :str |None =Field (default =None ,min_length =1 ,max_length =64 )
    booking_enabled :bool |None =None 
    @field_validator ("timezone")
    @classmethod 
    def check_timezone (cls ,v :str |None )->str |None :
        return validate_iana_timezone (v )if v is not None else None 
class AdvisorProfileResponse (ResponseSchema ):
    id :UUID 
    organization_id :UUID 
    membership_id :UUID 
    display_name :str 
    license_number :str |None 
    jurisdictions :tuple [str ,...]
    supervisory_membership_id :UUID |None 
    timezone :str 
    booking_enabled :bool 
    created_at :datetime |None 
    updated_at :datetime |None 
class AdvisorBookingLinkResponse (ResponseSchema ):
    id :UUID 
    public_token :str 
    title :str 
    meeting_type_slug :str 
    meeting_type_title :str 
    duration_minutes :int 
    expires_at :datetime

# === /home/lugia/code/soen490/orbit/backend/app/api/v2/schemas/auth.py ===
from __future__ import annotations 
from uuid import UUID 
from pydantic import EmailStr ,Field ,field_validator 
from app .api .v2 .schemas .base import (RequestSchema ,ResponseSchema ,validate_iana_timezone ,)
class AdvisorRegisterRequest (RequestSchema ):
    display_name :str =Field (min_length =1 ,max_length =120 )
    email :EmailStr 
    password :str =Field (min_length =12 ,max_length =128 )
    organization_name :str |None =Field (default =None ,min_length =1 ,max_length =150 )
    timezone :str =Field (default ="America/Toronto",min_length =1 ,max_length =64 )
    @field_validator ("display_name")
    @classmethod 
    def strip_display_name (cls ,v :str )->str :
        clean =v .strip ()
        if not clean :
            raise ValueError ("display_name cannot be empty.")
        return clean 
    @field_validator ("timezone")
    @classmethod 
    def check_timezone (cls ,v :str )->str :
        return validate_iana_timezone (v )
class LoginRequest (RequestSchema ):
    email :EmailStr 
    password :str =Field (min_length =1 ,max_length =128 )
class ForgotPasswordRequest (RequestSchema ):
    email :EmailStr 
class ResetPasswordRequest (RequestSchema ):
    token :str =Field (min_length =20 ,max_length =256 )
    password :str =Field (min_length =12 ,max_length =128 )
class AdvisorSessionResponse (ResponseSchema ):
    identity_id :UUID 
    organization_id :UUID 
    subscription_id :UUID 
    membership_id :UUID 
    advisor_profile_id :UUID 
    email :EmailStr 
    display_name :str 
    timezone :str 
class LoginResponse (ResponseSchema ):
    expires_in :int 
    advisor :AdvisorSessionResponse 
class MessageResponse (ResponseSchema ):
    message :str

# === /home/lugia/code/soen490/orbit/backend/app/api/v2/schemas/base.py ===
from __future__ import annotations 
import re 
from datetime import datetime 
from zoneinfo import ZoneInfo ,ZoneInfoNotFoundError 
from pydantic import BaseModel ,ConfigDict ,model_validator 
class RequestSchema (BaseModel ):
    """base for all ingress JSON request body: rejects unknown extra fields."""
    model_config =ConfigDict (extra ="forbid")
class ResponseSchema (BaseModel ):
    """
    base for all egress JSON responses:
    auto extract public params from entities
    and drops all unlisted private params.
    """
    model_config =ConfigDict (from_attributes =True ,frozen =True )
class TimeSlotInput (RequestSchema ):
    """base for requests that accept a [start, end)."""
    start_at :datetime 
    end_at :datetime 
    @model_validator (mode ="after")
    def validate_window (self )->TimeSlotInput :
        if self .start_at .tzinfo is None or self .end_at .tzinfo is None :
            raise ValueError ("start_at and end_at must include a timezone offset.")
        if self .end_at <=self .start_at :
            raise ValueError ("end_at must be strictly after start_at.")
        return self 
def validate_iana_timezone (tz_name :str )->str :
    try :
        ZoneInfo (tz_name )
    except (ZoneInfoNotFoundError ,KeyError ,ValueError )as exc :
        raise ValueError (f"Invalid IANA timezone: '{tz_name }'.")from exc 
    return tz_name 
def validate_north_american_phone (value :str |None )->str |None :
    if value is None or value .strip ()=="":
        return None 
    phone =value .strip ()
    if not re .fullmatch (r"\+?[\d\s().-]+",phone ):
        raise ValueError ("Please enter a valid Canadian phone number.")
    digits =re .sub (r"\D","",phone )
    if len (digits )==11 and digits .startswith ("1"):
        digits =digits [1 :]
    elif len (digits )!=10 :
        raise ValueError ("Please enter a valid 10-digit phone number.")
    if digits [0 ]not in "23456789"or digits [3 ]not in "23456789":
        raise ValueError ("Please enter a valid Canadian phone number.")
    return phone

# === /home/lugia/code/soen490/orbit/backend/app/api/v2/schemas/clients.py ===
from __future__ import annotations 
from datetime import date ,datetime 
from uuid import UUID 
from pydantic import EmailStr ,Field ,field_validator 
from app .api .v2 .schemas .base import (RequestSchema ,ResponseSchema ,validate_north_american_phone ,)
from app .domain .enums import ClientStatus ,OnboardingStage 
class _ClientMutableFields (RequestSchema ):
    email :EmailStr |None =None 
    phone :str |None =None 
    address :str |None =None 
    date_of_birth :date |None =None 
    occupation :str |None =None 
    onboarding_stage :OnboardingStage |None =None 
    @field_validator ("address","occupation",mode ="before")
    @classmethod 
    def empty_string_to_none (cls ,v :object )->object :
        if isinstance (v ,str )and v .strip ()=="":
            return None 
        return v 
    @field_validator ("phone")
    @classmethod 
    def check_phone (cls ,v :str |None )->str |None :
        return validate_north_american_phone (v )
class ClientCreateRequest (_ClientMutableFields ):
    display_name :str =Field (min_length =1 ,max_length =200 )
class ClientUpdateRequest (_ClientMutableFields ):
    display_name :str |None =Field (default =None ,min_length =1 ,max_length =200 )
    last_contacted_at :datetime |None =None 
    status :ClientStatus |None =None 
class ClientResponse (ResponseSchema ):
    id :UUID 
    organization_id :UUID 
    subscription_id :UUID 
    display_name :str 
    email :str |None 
    phone :str |None 
    address :str |None 
    date_of_birth :date |None 
    age :int |None 
    last_contacted_at :datetime |None 
    occupation :str |None 
    onboarding_stage :OnboardingStage |None 
    primary_advisor_membership_id :UUID |None 
    status :ClientStatus 
    created_at :datetime |None 
    updated_at :datetime |None

# === /home/lugia/code/soen490/orbit/backend/app/api/v2/schemas/financials.py ===
from __future__ import annotations 
from datetime import date ,datetime 
from decimal import Decimal 
from typing import Annotated ,Literal 
from uuid import UUID 
from pydantic import Field ,field_validator 
from app .api .v2 .schemas .base import RequestSchema ,ResponseSchema 
from app .domain .enums import CashFlowFrequency ,FinancialSnapshotStatus ,RiskTolerance 
def _clean_description (value :str )->str :
    clean =value .strip ()
    if not clean :
        raise ValueError ("Description cannot be blank.")
    return clean 
class FinancialSummaryUpsertRequest (RequestSchema ):
    annual_income :Decimal |None =Field (default =None ,ge =0 ,max_digits =14 ,decimal_places =2 )
    risk_tolerance :RiskTolerance |None =None 
    target_retirement_age :int |None =Field (default =None ,ge =0 ,le =130 )
class FinancialSummaryResponse (ResponseSchema ):
    id :UUID 
    client_id :UUID 
    annual_income :Decimal |None 
    risk_tolerance :RiskTolerance |None 
    target_retirement_age :int |None 
    created_at :datetime |None 
    updated_at :datetime |None 
class ExpenseInput (RequestSchema ):
    description :str =Field (min_length =1 ,max_length =120 )
    amount :Decimal =Field (gt =0 ,max_digits =14 ,decimal_places =2 )
    frequency :CashFlowFrequency 
    _validate_desc =field_validator ("description")(_clean_description )
class IncomeInput (RequestSchema ):
    description :str =Field (min_length =1 ,max_length =120 )
    amount :Decimal =Field (gt =0 ,max_digits =14 ,decimal_places =2 )
    frequency :CashFlowFrequency 
    _validate_desc =field_validator ("description")(_clean_description )
class AssetInput (RequestSchema ):
    description :str =Field (min_length =1 ,max_length =120 )
    value :Decimal =Field (gt =0 ,max_digits =14 ,decimal_places =2 )
    _validate_desc =field_validator ("description")(_clean_description )
class DebtInput (RequestSchema ):
    description :str =Field (min_length =1 ,max_length =120 )
    balance :Decimal =Field (gt =0 ,max_digits =14 ,decimal_places =2 )
    interest_rate :Decimal =Field (ge =0 ,max_digits =5 ,decimal_places =2 )
    _validate_desc =field_validator ("description")(_clean_description )
class ExpenseResponse (ResponseSchema ):
    id :UUID 
    description :str 
    amount :Decimal 
    frequency :CashFlowFrequency 
class IncomeResponse (ResponseSchema ):
    id :UUID 
    description :str 
    amount :Decimal 
    frequency :CashFlowFrequency 
class AssetResponse (ResponseSchema ):
    id :UUID 
    description :str 
    value :Decimal 
class DebtResponse (ResponseSchema ):
    id :UUID 
    description :str 
    balance :Decimal 
    interest_rate :Decimal 
class FinancialSnapshotCreateRequest (RequestSchema ):
    as_of_date :date |None =None 
    label :str |None =Field (default =None ,max_length =120 )
    annual_income :Decimal |None =Field (default =None ,ge =0 ,max_digits =14 ,decimal_places =2 )
    risk_tolerance :RiskTolerance |None =None 
    target_retirement_age :int |None =Field (default =None ,ge =0 ,le =130 )
    clone_from_latest :bool =False 
    expenses :list [ExpenseInput ]|None =Field (default =None ,max_length =100 )
    incomes :list [IncomeInput ]|None =Field (default =None ,max_length =100 )
    assets :list [AssetInput ]|None =Field (default =None ,max_length =100 )
    debts :list [DebtInput ]|None =Field (default =None ,max_length =100 )
class FinancialSnapshotReplaceRequest (RequestSchema ):
    as_of_date :date |None =None 
    label :str |None =Field (default =None ,max_length =120 )
    annual_income :Decimal |None =Field (default =None ,ge =0 ,max_digits =14 ,decimal_places =2 )
    risk_tolerance :RiskTolerance |None =None 
    target_retirement_age :int |None =Field (default =None ,ge =0 ,le =130 )
    expenses :list [ExpenseInput ]=Field (default_factory =list ,max_length =100 )
    incomes :list [IncomeInput ]=Field (default_factory =list ,max_length =100 )
    assets :list [AssetInput ]=Field (default_factory =list ,max_length =100 )
    debts :list [DebtInput ]=Field (default_factory =list ,max_length =100 )
class PeriodTotalsResponse (ResponseSchema ):
    weekly_total :Decimal 
    monthly_total :Decimal 
    annual_total :Decimal 
class FinancialSnapshotTotalsResponse (ResponseSchema ):
    expenses :PeriodTotalsResponse 
    income :PeriodTotalsResponse 
    revenue :PeriodTotalsResponse 
    assets_total :Decimal 
    debts_total :Decimal 
    net_worth :Decimal 
class FinancialSnapshotMetadataResponse (ResponseSchema ):
    id :UUID 
    client_id :UUID 
    version_number :int 
    as_of_date :date 
    label :str |None 
    annual_income :Decimal |None 
    risk_tolerance :RiskTolerance |None 
    target_retirement_age :int |None 
    status :FinancialSnapshotStatus 
    finalized_at :datetime |None 
    created_at :datetime |None 
    updated_at :datetime |None 
class FinancialSnapshotDetailResponse (ResponseSchema ):
    snapshot :FinancialSnapshotMetadataResponse 
    expenses :list [ExpenseResponse ]
    incomes :list [IncomeResponse ]
    assets :list [AssetResponse ]
    debts :list [DebtResponse ]
    totals :FinancialSnapshotTotalsResponse 
class EmergencyFundIssueResponse (ResponseSchema ):
    type :Literal ["emergency_fund"]
    title :str 
    status :Literal ["healthy","needs_action"]
    current_amount :Decimal 
    target_amount :Decimal 
    months_covered :Decimal 
    target_months :int 
class HighInterestDebtIssueResponse (ResponseSchema ):
    type :Literal ["high_interest_debt"]
    title :str 
    status :Literal ["high_priority"]
    debt_id :UUID 
    description :str 
    balance :Decimal 
    interest_rate :Decimal 
class CashFlowIssueResponse (ResponseSchema ):
    type :Literal ["cash_flow"]
    title :str 
    status :Literal ["healthy","needs_action"]
    monthly_income :Decimal 
    monthly_expenses :Decimal 
    monthly_cash_flow :Decimal 
ActionableIssueResponse =Annotated [EmergencyFundIssueResponse |HighInterestDebtIssueResponse |CashFlowIssueResponse ,Field (discriminator ="type"),]

# === /home/lugia/code/soen490/orbit/backend/app/api/v2/schemas/meetings.py ===
from __future__ import annotations 
from datetime import datetime 
from uuid import UUID 
from pydantic import Field 
from app .api .v2 .schemas .base import RequestSchema ,ResponseSchema ,TimeSlotInput 
from app .domain .enums import MeetingCompletionStatus ,MeetingMode ,OnboardingStage 
class MeetingCreateRequest (TimeSlotInput ):
    title :str =Field (min_length =1 ,max_length =200 )
    client_id :UUID |None =None 
    meeting_mode :MeetingMode =MeetingMode .VIDEO 
    category :str |None =Field (default =None ,max_length =100 )
    agenda :str |None =Field (default =None ,max_length =5000 )
    location_or_platform :str |None =Field (default =None ,max_length =150 )
    is_busy :bool =True 
    create_google_meet :bool =False 
class MeetingRescheduleRequest (TimeSlotInput ):
    pass 
class MeetingStatusUpdateRequest (RequestSchema ):
    completion_status :MeetingCompletionStatus 
class MeetingResponse (ResponseSchema ):
    id :UUID 
    client_id :UUID |None 
    advisor_membership_id :UUID |None 
    title :str 
    category :str |None 
    agenda :str |None 
    meeting_mode :MeetingMode 
    location_or_platform :str |None 
    meeting_url :str |None 
    meeting_code :str |None 
    external_event_id :str |None 
    is_busy :bool 
    scheduled_at :datetime 
    ends_at :datetime 
    duration_minutes :int 
    completion_status :MeetingCompletionStatus 
    created_at :datetime |None 
    updated_at :datetime |None 
class MeetingListItemResponse (MeetingResponse ):
    client_display_name :str |None =None 
    client_onboarding_stage :OnboardingStage |None =None

# === /home/lugia/code/soen490/orbit/backend/app/api/v2/schemas/notes.py ===
from __future__ import annotations 
from datetime import datetime 
from uuid import UUID 
from pydantic import Field 
from app .api .v2 .schemas .base import RequestSchema ,ResponseSchema 
class NoteCreateRequest (RequestSchema ):
    title :str =Field (min_length =1 ,max_length =250 )
    content :str =Field (min_length =1 ,max_length =20_000 )
class NoteUpdateRequest (RequestSchema ):
    title :str |None =Field (default =None ,min_length =1 ,max_length =250 )
    content :str |None =Field (default =None ,min_length =1 ,max_length =20_000 )
class NoteResponse (ResponseSchema ):
    id :UUID 
    client_id :UUID 
    title :str 
    content :str 
    version :int 
    author_membership_id :UUID |None 
    author_agent_id :UUID |None 
    created_at :datetime |None 
    updated_at :datetime |None

# === /home/lugia/code/soen490/orbit/backend/app/api/v2/schemas/protection_needs.py ===
from __future__ import annotations 
from datetime import datetime 
from decimal import Decimal 
from uuid import UUID 
from pydantic import Field 
from app .api .v2 .schemas .base import RequestSchema ,ResponseSchema 
from app .domain .enums import ProtectionNeedType 
class ProtectionNeedCreateItem (RequestSchema ):
    need_type :ProtectionNeedType 
    amount :Decimal =Field (ge =0 ,max_digits =14 ,decimal_places =2 )
    is_secured :bool =False 
class ProtectionNeedsCreateRequest (RequestSchema ):
    protection_needs :list [ProtectionNeedCreateItem ]=Field (min_length =1 ,max_length =50 )
class ProtectionNeedUpdateRequest (RequestSchema ):
    need_type :ProtectionNeedType |None =None 
    amount :Decimal |None =Field (default =None ,ge =0 ,max_digits =14 ,decimal_places =2 )
    is_secured :bool |None =None 
class ProtectionNeedResponse (ResponseSchema ):
    id :UUID 
    client_id :UUID 
    need_type :ProtectionNeedType 
    amount :Decimal 
    is_secured :bool 
    created_at :datetime |None 
    updated_at :datetime |None

# === /home/lugia/code/soen490/orbit/backend/app/api/v2/schemas/public_booking.py ===
from datetime import date ,datetime 
from uuid import UUID 
from pydantic import EmailStr ,Field ,field_validator 
from app .api .v2 .schemas .base import (RequestSchema ,ResponseSchema ,TimeSlotInput ,validate_iana_timezone ,validate_north_american_phone ,)
from app .domain .enums import BookingStatus ,MeetingMode 
class PublicMeetingTypeSchema (ResponseSchema ):
    slug :str 
    title :str 
    description :str |None 
    duration_minutes :int 
    meeting_mode :MeetingMode 
class PublicBookableSlotSchema (ResponseSchema ):
    start_at :datetime 
    end_at :datetime 
    duration_minutes :int 
class DailyAvailabilitySummarySchema (ResponseSchema ):
    calendar_date :date 
    total_available_slots :int 
    earliest_slot_start :datetime |None 
    slots :list [PublicBookableSlotSchema ]
class WeeklyAvailabilityResponse (ResponseSchema ):
    advisor_display_name :str 
    meeting_type :PublicMeetingTypeSchema 
    slots :list [PublicBookableSlotSchema ]
class MonthlyAvailabilityResponse (ResponseSchema ):
    advisor_display_name :str 
    meeting_type :PublicMeetingTypeSchema 
    days :list [DailyAvailabilitySummarySchema ]
class AcquireSlotHoldRequest (TimeSlotInput ):
    prospect_timezone :str =Field (default ="UTC",min_length =1 ,max_length =64 )
    idempotency_key :str =Field (min_length =8 ,max_length =128 )
    @field_validator ("prospect_timezone")
    @classmethod 
    def check_tz (cls ,v :str )->str :
        return validate_iana_timezone (v )
class RescheduleBookingRequest (TimeSlotInput ):
    cancel_token :str =Field (min_length =16 ,max_length =256 )
class ConfirmBookingRequest (RequestSchema ):
    email :EmailStr 
    full_name :str =Field (min_length =1 ,max_length =200 )
    phone :str |None =Field (default =None ,max_length =40 )
    company_name :str |None =Field (default =None ,max_length =200 )
    meeting_topic :str |None =Field (default =None ,max_length =250 )
    prospect_notes :str |None =Field (default =None ,max_length =2000 )
    @field_validator ("phone")
    @classmethod 
    def check_phone (cls ,v :str |None )->str |None :
        return validate_north_american_phone (v )
class CancelBookingRequest (RequestSchema ):
    cancel_token :str =Field (min_length =16 ,max_length =256 )
    reason :str |None =Field (default =None ,max_length =500 )
class BookingStatusResponse (ResponseSchema ):
    booking_id :UUID 
    status :BookingStatus 
    start_at :datetime 
    end_at :datetime 
    cancelled_at :datetime |None =None 
class SlotHoldResponse (BookingStatusResponse ):
    hold_expires_at :datetime 
class ConfirmedBookingResponse (BookingStatusResponse ):
    prospect_timezone :str 
    meeting_topic :str |None 
    cancel_token :str

# === /home/lugia/code/soen490/orbit/backend/app/api/v2/schemas/tasks.py ===
from __future__ import annotations 
from datetime import date ,datetime 
from uuid import UUID 
from pydantic import AwareDatetime ,Field ,model_validator 
from app .api .v2 .schemas .base import RequestSchema ,ResponseSchema 
from app .domain .enums import (OnboardingStage ,TaskCategory ,TaskPriority ,TaskStatus ,TaskType ,)
from app .services .sla_cal import UrgencyState 
class TaskCreateRequest (RequestSchema ):
    title :str =Field (min_length =1 ,max_length =2000 )
    task_type :TaskType =TaskType .GENERAL 
    category :TaskCategory =TaskCategory .PRESENTATIONS 
    description :str |None =Field (default =None ,max_length =5000 )
    client_id :UUID |None =None 
    meeting_id :UUID |None =None 
    priority :TaskPriority =TaskPriority .MEDIUM 
    onboarding_stage :OnboardingStage |None =None 
    due_at :AwareDatetime |None =None 
    task_status :TaskStatus =TaskStatus .TODO 
    last_contacted_at :AwareDatetime |None =None 
    @model_validator (mode ="after")
    def validate_follow_up_fields (self )->TaskCreateRequest :
        if self .task_type ==TaskType .FOLLOW_UP :
            missing =[name for name ,val in (("client_id",self .client_id ),("onboarding_stage",self .onboarding_stage ),("due_at",self .due_at ),)if val is None ]
            if missing :
                raise ValueError (f"Follow-up tasks require: {', '.join (missing )}.")
        return self 
class TaskUpdateRequest (RequestSchema ):
    title :str |None =Field (default =None ,min_length =1 ,max_length =2000 )
    category :TaskCategory |None =None 
    description :str |None =Field (default =None ,max_length =5000 )
    priority :TaskPriority |None =None 
    onboarding_stage :OnboardingStage |None =None 
    due_at :AwareDatetime |None =None 
    task_status :TaskStatus |None =None 
    expected_version :int |None =Field (default =None ,ge =1 )
    @model_validator (mode ="after")
    def reject_null_required_fields (self )->TaskUpdateRequest :
        for field in ("title","category","priority","task_status"):
            if field in self .model_fields_set and getattr (self ,field )is None :
                raise ValueError (f"'{field }' cannot be null.")
        return self 
class TaskResponse (ResponseSchema ):
    id :UUID 
    client_id :UUID |None 
    meeting_id :UUID |None 
    advisor_membership_id :UUID |None 
    task_type :TaskType 
    category :TaskCategory 
    title :str 
    description :str |None 
    priority :TaskPriority 
    onboarding_stage :OnboardingStage |None 
    due_at :datetime |None 
    task_status :TaskStatus 
    completed_at :datetime |None 
    version :int 
    created_at :datetime |None 
    updated_at :datetime |None 
    client_display_name :str |None =None 
    client_last_contacted_at :datetime |None =None 
    urgency_state :UrgencyState |None =None 
    urgency_color :str |None =None 
class PriorityActionItemResponse (ResponseSchema ):
    task_id :UUID 
    client_id :UUID 
    client_name :str 
    title :str 
    onboarding_stage :OnboardingStage |None 
    due_date :date 
    priority :TaskPriority 
    task_status :TaskStatus 
    urgency :str 
    days_until_due :int 
    urgency_reason :str 
class PriorityActionsListResponse (ResponseSchema ):
    items :list [PriorityActionItemResponse ]
    total :int

# === /home/lugia/code/soen490/orbit/backend/app/dependencies/authentication.py ===
from __future__ import annotations 
import base64 
import hashlib 
import hmac 
import json 
import time 
from collections .abc import Mapping 
from dataclasses import dataclass 
from uuid import UUID 
from fastapi import Cookie ,Header 
from app .core .config import settings 
from app .domain .exceptions import AuthenticationError 
TOKEN_LIFETIME_SECONDS =60 *60 
@dataclass (frozen =True ,slots =True )
class AuthPrincipal :
    """Authenticated tenant-scoped advisor context extracted from JWT."""
    identity_id :UUID 
    organization_id :UUID 
    subscription_id :UUID 
    membership_id :UUID 
    email :str 
    @property 
    def actor_type (self )->str :
        return "membership"
    @property 
    def actor_id (self )->UUID :
        return self .membership_id 
def create_access_token (principal :AuthPrincipal )->str :
    now =int (time .time ())
    header ={"alg":"HS256","typ":"JWT"}
    payload ={"sub":str (principal .identity_id ),"org_id":str (principal .organization_id ),"sub_id":str (principal .subscription_id ),"mem_id":str (principal .membership_id ),"email":principal .email ,"iat":now ,"exp":now +TOKEN_LIFETIME_SECONDS ,}
    signing_input =f"{_encode_json (header )}.{_encode_json (payload )}"
    signature =hmac .new (_secret (),signing_input .encode (),hashlib .sha256 ).digest ()
    return f"{signing_input }.{_encode (signature )}"
def decode_access_token (token :str )->AuthPrincipal :
    try :
        header_part ,payload_part ,signature_part =token .split (".")
        signing_input =f"{header_part }.{payload_part }"
        expected_signature =hmac .new (_secret (),signing_input .encode (),hashlib .sha256 ).digest ()
        if not hmac .compare_digest (_decode (signature_part ),expected_signature ):
            raise ValueError ("Invalid signature")
        header =json .loads (_decode (header_part ))
        payload =json .loads (_decode (payload_part ))
        if header !={"alg":"HS256","typ":"JWT"}:
            raise ValueError ("Invalid token header")
        if int (payload ["exp"])<=int (time .time ()):
            raise ValueError ("Expired token")
        return AuthPrincipal (identity_id =UUID (payload ["sub"]),organization_id =UUID (payload ["org_id"]),subscription_id =UUID (payload ["sub_id"]),membership_id =UUID (payload ["mem_id"]),email =str (payload ["email"]),)
    except KeyError ,TypeError ,ValueError ,json .JSONDecodeError ,RuntimeError :
        raise AuthenticationError ("Not authenticated.")from None 
async def get_optional_principal (authorization :str |None =Header (default =None ),session_token :str |None =Cookie (default =None ,alias =settings .V2_SESSION_COOKIE_NAME ),)->AuthPrincipal |None :
    if authorization and authorization .startswith ("Bearer "):
        token =authorization [7 :].strip ()
    elif session_token :
        token =session_token 
    else :
        return None 
    try :
        return decode_access_token (token )
    except AuthenticationError :
        return None 
def get_current_principal (authorization :str |None =Header (default =None ),session_token :str |None =Cookie (default =None ,alias =settings .V2_SESSION_COOKIE_NAME ),)->AuthPrincipal :
    if authorization and authorization .startswith ("Bearer "):
        token =authorization [7 :].strip ()
    elif session_token :
        token =session_token 
    else :
        raise AuthenticationError ("Not authenticated.")
    return decode_access_token (token )
get_current_advisor =get_current_principal 
def _encode (value :bytes )->str :
    return base64 .urlsafe_b64encode (value ).rstrip (b"=").decode ()
def _decode (value :str )->bytes :
    return base64 .urlsafe_b64decode (value +"="*(-len (value )%4 ))
def _encode_json (value :Mapping [str ,object ])->str :
    return _encode (json .dumps (value ,separators =(",",":"),sort_keys =True ).encode ())
def validate_auth_secret ()->bytes :
    secret =settings .ORBIT_AUTH_SECRET .encode ()
    if len (secret )<32 :
        raise RuntimeError ("ORBIT_AUTH_SECRET must contain at least 32 bytes")
    return secret 
_secret =validate_auth_secret

# === /home/lugia/code/soen490/orbit/backend/app/dependencies/db.py ===
import psycopg 
from sqlalchemy import create_engine 
from sqlalchemy .orm import sessionmaker 
from app .core .config import settings 
engine =create_engine (settings .sqlalchemy_database_uri ,pool_pre_ping =True ,pool_size =settings .DB_POOL_SIZE ,max_overflow =settings .DB_MAX_OVERFLOW ,)
SessionLocal =sessionmaker (autocommit =False ,autoflush =False ,bind =engine )
def get_connection (user_id :str |None =None ,user_type :str ="System"):
    conn =psycopg .connect (settings .psycopg_database_uri )
    with conn .cursor ()as cur :
        cur .execute ("""
            SELECT
                set_config('audit.user_id', %s, true),
                set_config('audit.user_type', %s, true)
            """,(str (user_id )if user_id else "",user_type ),)
    return conn 
def get_admin_connection ():
    """Privileged connection for migrations and test infrastructure."""
    return psycopg .connect (settings .admin_psycopg_database_uri )

# === /home/lugia/code/soen490/orbit/backend/app/dependencies/uow.py ===
from __future__ import annotations 
from datetime import UTC ,datetime 
from fastapi import Depends ,Request 
from app .domain .authorization import AbstractAuthorizer ,PrimaryAdvisorAuthorizer 
from app .domain .uow import AbstractUnitOfWork 
from app .infrastructure .uow import SqlAlchemyUnitOfWork 
from app .services .advisors import AdvisorService 
from app .services .auth import AuthService 
from app .services .clients import ClientService 
from app .services .financial_snapshots import FinancialSnapshotService 
from app .services .google_meet import GoogleMeetService 
from app .services .meetings import MeetingService 
from app .services .notes import NoteService 
from app .services .protection_needs import ProtectionNeedService 
from app .services .public_booking import PublicBookingService 
from app .services .tasks import TaskService 
def get_clock ()->datetime :
    return datetime .now (tz =UTC )
def get_uow (request :Request )->AbstractUnitOfWork :
    session_factory =getattr (request .app .state ,"session_factory",None )
    if session_factory is None :
        raise RuntimeError ("app.state.session_factory is not initialized. "  "Ensure FastAPI lifespan is active or override 'get_uow' in tests.")
    return SqlAlchemyUnitOfWork (session_factory )
def get_authorizer ()->AbstractAuthorizer :
    """Swap to OpenFGAAuthorizer here once OpenFGA is enabled."""
    return PrimaryAdvisorAuthorizer ()
def get_auth_service (uow :AbstractUnitOfWork =Depends (get_uow ))->AuthService :
    return AuthService (uow )
def get_advisor_service (uow :AbstractUnitOfWork =Depends (get_uow ))->AdvisorService :
    return AdvisorService (uow )
def get_client_service (uow :AbstractUnitOfWork =Depends (get_uow ),authorizer :AbstractAuthorizer =Depends (get_authorizer ),)->ClientService :
    return ClientService (uow ,authorizer )
def get_public_booking_service (uow :AbstractUnitOfWork =Depends (get_uow ),)->PublicBookingService :
    return PublicBookingService (uow )
def get_note_service (uow :AbstractUnitOfWork =Depends (get_uow ),authorizer :AbstractAuthorizer =Depends (get_authorizer ),)->NoteService :
    return NoteService (uow ,authorizer )
def get_google_meet_service (uow :AbstractUnitOfWork =Depends (get_uow ),)->GoogleMeetService :
    return GoogleMeetService (uow )
def get_meeting_service (uow :AbstractUnitOfWork =Depends (get_uow ),authorizer :AbstractAuthorizer =Depends (get_authorizer ),google_meet :GoogleMeetService =Depends (get_google_meet_service ),)->MeetingService :
    return MeetingService (uow ,authorizer ,google_meet )
def get_task_service (uow :AbstractUnitOfWork =Depends (get_uow ),authorizer :AbstractAuthorizer =Depends (get_authorizer ),)->TaskService :
    return TaskService (uow ,authorizer )
def get_protection_need_service (uow :AbstractUnitOfWork =Depends (get_uow ),authorizer :AbstractAuthorizer =Depends (get_authorizer ),)->ProtectionNeedService :
    return ProtectionNeedService (uow ,authorizer )
def get_financial_snapshot_service (uow :AbstractUnitOfWork =Depends (get_uow ),authorizer :AbstractAuthorizer =Depends (get_authorizer ),)->FinancialSnapshotService :
    return FinancialSnapshotService (uow ,authorizer )

# === /home/lugia/code/soen490/orbit/backend/app/services/actionable_issues.py ===
from __future__ import annotations 
from decimal import Decimal 
from typing import Any 
EMERGENCY_FUND_MONTHS =3 
HIGH_INTEREST_DEBT_THRESHOLD =Decimal (10 )
def calculate_actionable_issues (snapshot :dict [str ,Any ])->list [dict [str ,Any ]]:
    """Derives actionable financial health flags from a normalized snapshot dict."""
    issues :list [dict [str ,Any ]]=[]
    expenses =snapshot ["expenses"]
    income =snapshot ["income"]
    assets =snapshot ["assets"]
    debts =snapshot ["debts"]
    totals =snapshot ["totals"]
    monthly_expenses =Decimal (totals ["expenses"]["monthly_total"])
    emergency_assets =[asset for asset in assets if asset ["description"].strip ().lower ()=="emergency fund"]
    if expenses and emergency_assets and monthly_expenses >0 :
        emergency_savings =sum ((Decimal (asset ["value"])for asset in emergency_assets ),Decimal (0 ),)
        target =monthly_expenses *EMERGENCY_FUND_MONTHS 
        months_covered =(emergency_savings /monthly_expenses ).quantize (Decimal ("0.1"))
        is_healthy =emergency_savings >=target 
        issues .append ({"type":"emergency_fund","title":("Emergency Fund on Target"if is_healthy else "Low Emergency Fund"),"status":"healthy"if is_healthy else "needs_action","current_amount":emergency_savings ,"target_amount":target ,"months_covered":months_covered ,"target_months":EMERGENCY_FUND_MONTHS ,})
    for debt in debts :
        interest_rate =Decimal (debt ["interest_rate"])
        if interest_rate >=HIGH_INTEREST_DEBT_THRESHOLD :
            issues .append ({"type":"high_interest_debt","title":"High-Interest Debt","status":"high_priority","debt_id":debt ["id"],"description":debt ["description"],"balance":Decimal (debt ["balance"]),"interest_rate":interest_rate ,})
    if income and expenses :
        monthly_income =Decimal (totals ["income"]["monthly_total"])
        monthly_cash_flow =Decimal (totals ["revenue"]["monthly_total"])
        if monthly_cash_flow >0 :
            title ="Positive Monthly Cash Flow"
            status ="healthy"
        elif monthly_cash_flow <0 :
            title ="Negative Monthly Cash Flow"
            status ="needs_action"
        else :
            title ="Balanced Monthly Cash Flow"
            status ="needs_action"
        issues .append ({"type":"cash_flow","title":title ,"status":status ,"monthly_income":monthly_income ,"monthly_expenses":monthly_expenses ,"monthly_cash_flow":monthly_cash_flow ,})
    return issues

# === /home/lugia/code/soen490/orbit/backend/app/services/advisors.py ===
from __future__ import annotations 
from datetime import datetime 
from enum import Enum 
from app .dependencies .authentication import AuthPrincipal 
from app .domain .entities import AdvisorProfile 
from app .domain .exceptions import AdvisorProfileNotFoundError 
from app .domain .structs import AdvisorBookingLinkSummary 
from app .domain .uow import AbstractUnitOfWork 
class _Unset (Enum ):
    TOKEN ="UNSET"
UNSET =_Unset .TOKEN 
class AdvisorService :
    def __init__ (self ,uow :AbstractUnitOfWork )->None :
        self ._uow =uow 
    async def get_my_profile (self ,principal :AuthPrincipal )->AdvisorProfile :
        async with self ._uow as uow :
            await uow .set_tenant_context (principal .organization_id ,actor_id =principal .actor_id ,actor_type =principal .actor_type ,)
            profile =await uow .advisors .get_by_membership_id (principal .organization_id ,principal .membership_id )
            if profile is None :
                raise AdvisorProfileNotFoundError ("Advisor profile not found.")
            return profile 
    async def list_my_booking_links (self ,principal :AuthPrincipal ,*,now :datetime )->list [AdvisorBookingLinkSummary ]:
        async with self ._uow as uow :
            await uow .set_tenant_context (principal .organization_id ,actor_id =principal .actor_id ,actor_type =principal .actor_type ,)
            return await uow .advisors .list_active_booking_links (principal .organization_id ,principal .subscription_id ,principal .membership_id ,now =now ,)
    async def update_my_profile (self ,principal :AuthPrincipal ,*,display_name :str |None =None ,license_number :str |None |_Unset =UNSET ,jurisdictions :list [str ]|None |_Unset =UNSET ,timezone :str |None =None ,booking_enabled :bool |None =None ,)->AdvisorProfile :
        async with self ._uow as uow :
            await uow .set_tenant_context (principal .organization_id ,actor_id =principal .actor_id ,actor_type =principal .actor_type ,)
            profile =await uow .advisors .get_by_membership_id (principal .organization_id ,principal .membership_id ,for_update =True )
            if profile is None :
                raise AdvisorProfileNotFoundError ("Advisor profile not found.")
            if display_name is not None :
                profile .display_name =display_name .strip ()
            if license_number is not UNSET :
                profile .license_number =(str (license_number ).strip ()if license_number else None )
            if jurisdictions is not UNSET :
                profile .jurisdictions =tuple (j .strip ()for j in (jurisdictions or [])if j .strip ())
            if timezone is not None :
                profile .timezone =timezone 
            if booking_enabled is not None :
                profile .booking_enabled =booking_enabled 
            profile .__post_init__ ()
            await uow .advisors .save (profile )
            await uow .commit ()
            return profile

# === /home/lugia/code/soen490/orbit/backend/app/services/ai_gateway.py ===
"""Single entry point for every AI model call in Orbit.

Every request to an AI model must go through ``AIGateway.complete``. The
gateway guarantees three things:

1. Masking is always applied. Callers must pass a masker; the payload is
   masked before it is serialized, and a final PII check on every message
   (system prompt and payload) refuses to send anything that still looks
   like an email, phone number or SIN. Client data belongs in the payload,
   never in the system prompt.
2. Providers are tried in order. Ollama is the main provider and an
   OpenAI-compatible API is the fallback. Transient failures (timeouts,
   connection errors, 429 and 5xx responses) are retried before moving on.
   Callers that need structured output pass ``json_mode=True`` and every
   provider is asked to return valid JSON.
3. Failures are clean. When every provider fails, the gateway raises
   ``AIGatewayError`` with a generic message. Logs record the provider,
   attempt and failure category only, never prompts, responses or
   exception messages, which may contain client data.

No other module may call an AI model directly (see
``tests/test_ai_gateway.py::test_no_direct_model_calls_outside_gateway``).
"""
import json 
import math 
import os 
import time 
from collections .abc import Callable ,Sequence 
from typing import Any ,Protocol 
import httpx 
from app .core .security .patterns import PII_PATTERN 
from app .observability .logging_config import get_logger 
logger =get_logger ("app.services.ai_gateway")
DEFAULT_TIMEOUT_SECONDS =5.0 
DEFAULT_MAX_RETRIES =1 
MAX_RETRIES_LIMIT =3 
RETRY_BACKOFF_SECONDS =0.5 
TEMPERATURE =0.2 
class AIGatewayError (Exception ):
    """Raised when no provider could answer. The message never contains PII."""
    def __init__ (self ,message :str ="AI providers are unavailable.")->None :
        super ().__init__ (message )
class ProviderError (Exception ):
    """A provider call failed.

    ``reason`` is a short category (``timeout``, ``connection``, ``http_503``,
    ``invalid_response``...) that is safe to log.
    """
    def __init__ (self ,reason :str ,*,retryable :bool )->None :
        super ().__init__ (reason )
        self .reason =reason 
        self .retryable =retryable 
class Masker (Protocol ):
    def mask (self ,value :Any )->Any :...
class ChatProvider (Protocol ):
    name :str 
    model :str 
    def complete (self ,messages :list [dict ],timeout :float ,json_mode :bool =False )->str :...
def _post_json (url :str ,*,headers :dict ,body :dict ,timeout :float )->Any :
    """POST and return the decoded JSON body, mapping failures to ProviderError."""
    try :
        response =httpx .post (url ,headers =headers ,json =body ,timeout =timeout )
        response .raise_for_status ()
        return response .json ()
    except httpx .TimeoutException :
        raise ProviderError ("timeout",retryable =True )from None 
    except httpx .HTTPStatusError as error :
        status =error .response .status_code 
        retryable =status ==429 or status >=500 
        raise ProviderError (f"http_{status }",retryable =retryable )from None 
    except httpx .TransportError :
        raise ProviderError ("connection",retryable =True )from None 
    except ValueError :
        raise ProviderError ("invalid_response",retryable =False )from None 
class OllamaProvider :
    """Ollama's native chat API (``POST {base_url}/api/chat``)."""
    name ="ollama"
    def __init__ (self ,base_url :str ,model :str )->None :
        self .base_url =base_url .rstrip ("/")
        self .model =model 
    def complete (self ,messages :list [dict ],timeout :float ,json_mode :bool =False )->str :
        body :dict [str ,Any ]={"model":self .model ,"messages":messages ,"stream":False ,"options":{"temperature":TEMPERATURE },}
        if json_mode :
            body ["format"]="json"
        data =_post_json (f"{self .base_url }/api/chat",headers ={"Content-Type":"application/json"},body =body ,timeout =timeout ,)
        try :
            content =data ["message"]["content"]
        except KeyError ,TypeError :
            raise ProviderError ("invalid_response",retryable =False )from None 
        if not isinstance (content ,str ):
            raise ProviderError ("invalid_response",retryable =False )
        return content 
class OpenAICompatibleProvider :
    """Any OpenAI-compatible chat API (``POST {base_url}/chat/completions``)."""
    name ="openai-compatible"
    def __init__ (self ,base_url :str ,model :str ,api_key :str ="")->None :
        self .base_url =base_url .rstrip ("/")
        self .model =model 
        self .api_key =api_key 
    def complete (self ,messages :list [dict ],timeout :float ,json_mode :bool =False )->str :
        headers ={"Content-Type":"application/json"}
        if self .api_key :
            headers ["Authorization"]=f"Bearer {self .api_key }"
        body :dict [str ,Any ]={"model":self .model ,"temperature":TEMPERATURE ,"messages":messages ,}
        if json_mode :
            body ["response_format"]={"type":"json_object"}
        data =_post_json (f"{self .base_url }/chat/completions",headers =headers ,body =body ,timeout =timeout ,)
        try :
            content =data ["choices"][0 ]["message"]["content"]
        except KeyError ,IndexError ,TypeError :
            raise ProviderError ("invalid_response",retryable =False )from None 
        if not isinstance (content ,str ):
            raise ProviderError ("invalid_response",retryable =False )
        return content 
class AIGateway :
    """Masks, sends, retries and falls back. The only way to reach a model."""
    def __init__ (self ,providers :Sequence [ChatProvider ],*,timeout :float =DEFAULT_TIMEOUT_SECONDS ,max_retries :int =DEFAULT_MAX_RETRIES ,sleep :Callable [[float ],None ]=time .sleep ,)->None :
        if not providers :
            raise ValueError ("AIGateway needs at least one provider.")
        self .providers =list (providers )
        self .timeout =timeout 
        self .max_retries =max_retries 
        self ._sleep =sleep 
    def complete (self ,*,system_prompt :str ,payload :Any ,masker :Masker ,json_mode :bool =False ,)->str :
        """Mask ``payload``, send it with ``system_prompt`` and return the reply.

        The reply still contains placeholders; the caller restores them with
        the same masker. With ``json_mode`` the providers are asked to return
        valid JSON. Raises ``AIGatewayError`` if nothing could answer.
        """
        if masker is None :
            raise AIGatewayError ("Refusing to send an unmasked AI request.")
        contains_pii =getattr (masker ,"contains_pii",None )
        if callable (contains_pii )and contains_pii (system_prompt ):
            logger .warning ("AI request blocked: unmasked personal data detected",extra ={"role":"system"},)
            raise AIGatewayError ("Refusing to send an unmasked AI request.")
        user_content =json .dumps (masker .mask (payload ))
        messages =[{"role":"system","content":system_prompt },{"role":"user","content":user_content },]
        for message in messages :
            if PII_PATTERN .search (message ["content"]):
                logger .warning ("AI request blocked: unmasked personal data detected",extra ={"role":message ["role"]},)
                raise AIGatewayError ("Refusing to send an unmasked AI request.")
        for index ,provider in enumerate (self .providers ):
            if index >0 :
                logger .warning ("AI gateway falling back to next provider",extra ={"provider":provider .name },)
            content =self ._try_provider (provider ,messages ,json_mode )
            if content is not None :
                return content 
        logger .warning ("AI gateway: all providers failed")
        raise AIGatewayError ()
    def _try_provider (self ,provider :ChatProvider ,messages :list [dict ],json_mode :bool )->str |None :
        attempts =self .max_retries +1 
        for attempt in range (1 ,attempts +1 ):
            started =time .perf_counter ()
            logger .info ("AI gateway request sent",extra ={"provider":provider .name ,"model":provider .model ,"attempt":attempt ,"masked":True ,},)
            try :
                content =provider .complete (messages ,self .timeout ,json_mode )
            except ProviderError as error :
                reason ,retryable =error .reason ,error .retryable 
            except Exception :
                reason ,retryable ="unexpected_error",False 
            else :
                logger .info ("AI gateway request completed",extra ={"provider":provider .name ,"model":provider .model ,"attempt":attempt ,"duration_ms":round ((time .perf_counter ()-started )*1000 ),},)
                return content 
            logger .warning ("AI gateway provider attempt failed",extra ={"provider":provider .name ,"attempt":attempt ,"reason":reason ,},)
            if not retryable or attempt ==attempts :
                return None 
            self ._sleep (RETRY_BACKOFF_SECONDS *attempt )
        return None 
def _env (name :str )->str :
    return os .getenv (name ,"").strip ()
def timeout_from_env ()->float :
    """AI_TIMEOUT_SECONDS, falling back to the default if it is invalid."""
    raw =_env ("AI_TIMEOUT_SECONDS")
    if not raw :
        return DEFAULT_TIMEOUT_SECONDS 
    try :
        timeout =float (raw )
    except ValueError :
        logger .warning ("AI_TIMEOUT_SECONDS is not a number; using the default")
        return DEFAULT_TIMEOUT_SECONDS 
    if not math .isfinite (timeout )or timeout <=0 :
        logger .warning ("AI_TIMEOUT_SECONDS must be a positive number; using the default")
        return DEFAULT_TIMEOUT_SECONDS 
    return timeout 
def max_retries_from_env ()->int :
    """AI_MAX_RETRIES (0 to 3), falling back to the default if it is invalid."""
    raw =_env ("AI_MAX_RETRIES")
    if not raw :
        return DEFAULT_MAX_RETRIES 
    try :
        retries =int (raw )
    except ValueError :
        logger .warning ("AI_MAX_RETRIES is not a whole number; using the default")
        return DEFAULT_MAX_RETRIES 
    return min (max (retries ,0 ),MAX_RETRIES_LIMIT )
def _fallback_settings ()->tuple [str ,str ,str ]:
    """URL, model and key of the fallback, all read from ONE group.

    If any AI_FALLBACK_* variable is set, only that group is used. Otherwise
    the older AI_BASE_URL / AI_MODEL / AI_API_KEY group is used, so existing
    .env files keep working. The groups are never mixed, so a key configured
    for one server is never sent to another.
    """
    url =_env ("AI_FALLBACK_BASE_URL")
    model =_env ("AI_FALLBACK_MODEL")
    key =_env ("AI_FALLBACK_API_KEY")
    if url or model or key :
        if not (url and model ):
            logger .warning ("AI_FALLBACK_BASE_URL and AI_FALLBACK_MODEL must both be set; "  "the fallback provider is disabled")
        return url ,model ,key 
    return _env ("AI_BASE_URL"),_env ("AI_MODEL"),_env ("AI_API_KEY")
def providers_from_env ()->list [ChatProvider ]:
    """Ollama first (if configured), then the OpenAI-compatible fallback."""
    providers :list [ChatProvider ]=[]
    ollama_url ,ollama_model =_env ("AI_OLLAMA_BASE_URL"),_env ("AI_OLLAMA_MODEL")
    if ollama_url and ollama_model :
        providers .append (OllamaProvider (ollama_url ,ollama_model ))
    fallback_url ,fallback_model ,fallback_key =_fallback_settings ()
    if fallback_url and fallback_model :
        providers .append (OpenAICompatibleProvider (fallback_url ,fallback_model ,fallback_key ))
    return providers 
def build_ai_gateway ()->AIGateway |None :
    """Build the gateway from env vars, or None if no provider is configured."""
    providers =providers_from_env ()
    if not providers :
        return None 
    return AIGateway (providers ,timeout =timeout_from_env (),max_retries =max_retries_from_env (),)

# === /home/lugia/code/soen490/orbit/backend/app/services/ai_suggestions.py ===
"""Optional AI suggestions for the advisor's priority actions.

AI is strictly best-effort: if it is disabled, misconfigured, slow, or returns
something unusable, callers get a status of "disabled" or "unavailable" and an
empty list. It never raises, so the dashboard keeps working without it.

All model calls go through ``app.services.ai_gateway``; this module only builds
the prompt, picks a masking context per follow-up and restores the reply.
"""
import json 
import os 
from typing import Any 
from app .core .security .anonymizer import MaskingContext 
from app .observability .logging_config import get_logger 
from app .services .ai_gateway import AIGateway ,build_ai_gateway 
logger =get_logger ("app.services.ai_suggestions")
MAX_ITEMS_SENT =10 
MAX_SUGGESTIONS =5 
MAX_SUGGESTION_LENGTH =300 
SYSTEM_PROMPT =("You help a financial advisor decide what to do next. You receive a JSON "  "list of urgent follow-ups. For the most important ones, write one short, "  "concrete next step each (max 25 words). Do not invent facts that are not "  'in the input. Reply with JSON only, in the form {"suggestions": '  '[{"follow_up_id": "<id>", "text": "<next step>"}]}.'  " Preserve each follow_up_id and any personal-information placeholders "  "exactly as provided. Do not modify or invent placeholders.")
class PerItemMasker :
    """Masks item ``i`` of a list with its own context.
    Each follow-up gets its own placeholder namespace, so the model cannot
    move one client's details into another follow-up's suggestion.
    """
    def __init__ (self ,contexts :list [MaskingContext ])->None :
        self .contexts =contexts 
    def mask (self ,value :Any )->Any :
        if not isinstance (value ,list )or len (value )!=len (self .contexts ):
            raise ValueError ("PerItemMasker expects one item per context.")
        return [{k :v if k =="follow_up_id"else context .mask (v )for k ,v in item .items ()}for context ,item in zip (self .contexts ,value ,strict =True )]
    def contains_pii (self ,text :str )->bool :
        """Check for PII known to any follow-up context."""
        return any (context .contains_pii (text )for context in self .contexts )
def ai_suggestions_enabled ()->bool :
    return os .getenv ("AI_SUGGESTIONS_ENABLED","false").lower ()in {"1","true","yes",}
def get_ai_gateway ()->AIGateway |None :
    """The configured gateway, or None if AI suggestions are turned off."""
    if not ai_suggestions_enabled ():
        return None 
    gateway =build_ai_gateway ()
    if gateway is None :
        logger .warning ("AI suggestions enabled but no AI provider is configured")
    return gateway 
def _parse_suggestions (content :str )->list [dict ]:
    """Read the suggestions from the model's reply.

    Expects ``{"suggestions": [...]}`` but also accepts what small models
    often return instead: the JSON wrapped in prose or code fences, a bare
    list of suggestions, or a single suggestion object.
    """
    starts =[index for index in (content .find ("{"),content .find ("["))if index !=-1 ]
    if not starts :
        raise ValueError ("AI response did not contain JSON.")
    parsed ,_ =json .JSONDecoder ().raw_decode (content [min (starts ):])
    if isinstance (parsed ,list ):
        return parsed 
    if not isinstance (parsed ,dict ):
        raise TypeError ("AI response is not a JSON object or list.")
    if "suggestions"not in parsed :
        return [parsed ]if "follow_up_id"in parsed else []
    suggestions =parsed ["suggestions"]
    if not isinstance (suggestions ,list ):
        raise TypeError ("AI response 'suggestions' is not a list.")
    return suggestions 
def _to_prompt_item (action :dict )->dict :
    return {"follow_up_id":action ["follow_up_id"],"reason":action ["reason"],"financial_planning_stage":action .get ("financial_planning_stage"),"priority":action ["priority"],"urgency":action ["urgency_reason"],}
def get_suggestions (actions :list [dict ],gateway :AIGateway |None )->dict :
    """Return privacy-protected AI suggestions."""
    if gateway is None :
        return {"status":"disabled","suggestions":[]}
    if not actions :
        return {"status":"available","suggestions":[]}
    try :
        selected =actions [:MAX_ITEMS_SENT ]
        clients =[{"name":action .get ("client_name"),"email":action .get ("client_email"),"phone_number":action .get ("client_phone_number"),"address":action .get ("client_address"),"occupation":action .get ("client_occupation"),}for action in actions ]
        contexts =[MaskingContext (clients )for _ in selected ]
        context_by_id ={action ["follow_up_id"]:context for action ,context in zip (selected ,contexts ,strict =True )}
        content =gateway .complete (system_prompt =SYSTEM_PROMPT ,payload =[_to_prompt_item (action )for action in selected ],masker =PerItemMasker (contexts ),json_mode =True ,)
        raw_suggestions =_parse_suggestions (content )
        suggestions =[]
        for suggestion in raw_suggestions :
            if not isinstance (suggestion ,dict ):
                continue 
            follow_up_id =suggestion .get ("follow_up_id")
            text =suggestion .get ("text")
            if (isinstance (follow_up_id ,bool )or not isinstance (follow_up_id ,(int ,str ))or follow_up_id not in context_by_id or not isinstance (text ,str )):
                continue 
            text =text .strip ()
            if not text :
                continue 
            context =context_by_id [follow_up_id ]
            if context .has_unknown_placeholders (text ):
                continue 
            text =context .restore (text )
            suggestions .append ({"follow_up_id":follow_up_id ,"text":text [:MAX_SUGGESTION_LENGTH ],})
            if len (suggestions )==MAX_SUGGESTIONS :
                break 
        return {"status":"available","suggestions":suggestions ,}
    except Exception :
        logger .warning ("AI suggestions unavailable")
        return {"status":"unavailable","suggestions":[],}

# === /home/lugia/code/soen490/orbit/backend/app/services/auth.py ===
from __future__ import annotations 
import asyncio 
import hashlib 
import secrets 
from dataclasses import dataclass 
from datetime import UTC ,datetime ,timedelta 
from uuid import uuid7 
from app .core .config import settings 
from app .core .security .passwords import (DUMMY_PASSWORD_HASH ,hash_password_async ,verify_password_async ,)
from app .dependencies .authentication import AuthPrincipal ,create_access_token 
from app .domain .entities import AdvisorSessionRecord ,AuthzTupleSpec 
from app .domain .exceptions import (AuthenticationError ,InvalidCredentialsError ,InvalidResetTokenError ,)
from app .domain .uow import AbstractUnitOfWork 
from app .services .email import send_email 
RESET_TOKEN_TTL_MINUTES =30 
def _hash_reset_token (raw_token :str )->str :
    return hashlib .sha256 (raw_token .encode ("utf-8")).hexdigest ()
@dataclass (frozen =True ,slots =True )
class LoginResult :
    access_token :str 
    principal :AuthPrincipal 
    session :AdvisorSessionRecord 
class AuthService :
    def __init__ (self ,uow :AbstractUnitOfWork )->None :
        self ._uow =uow 
    async def register_advisor (self ,*,display_name :str ,email :str ,password :str ,organization_name :str |None =None ,timezone :str ="America/Toronto",now :datetime |None =None ,booking_token_prefix :str |None =None ,)->AdvisorSessionRecord :
        password_hash =await hash_password_async (password )
        identity_id =uuid7 ()
        org_id =uuid7 ()
        sub_id =uuid7 ()
        mem_id =uuid7 ()
        profile_id =uuid7 ()
        org_name =(organization_name or f"{display_name .strip ()}'s Practice").strip ()
        effective_now =now or datetime .now (UTC )
        async with self ._uow as uow :
            await uow .set_tenant_context (None ,bypass_rls =True ,actor_id =identity_id ,actor_type ="platform")
            record =await uow .identities .provision_local_advisor (identity_id =identity_id ,organization_id =org_id ,subscription_id =sub_id ,membership_id =mem_id ,advisor_profile_id =profile_id ,email =email ,display_name =display_name ,organization_name =org_name ,timezone =timezone ,password_hash =password_hash ,)
            await uow .set_tenant_context (org_id ,actor_id =mem_id ,actor_type ="membership")
            await uow .schedules .ensure_advisor_defaults (organization_id =org_id ,subscription_id =sub_id ,advisor_membership_id =mem_id ,display_name =record .display_name ,timezone =timezone ,now =effective_now ,token_prefix =booking_token_prefix ,)
            await uow .outbox .enqueue_tuple_upserts (organization_id =org_id ,aggregate_type ="membership",aggregate_id =mem_id ,tuples =[AuthzTupleSpec (user_key =f"membership:{mem_id }",relation ="owner",object_key =f"organization:{org_id }",),AuthzTupleSpec (user_key =f"organization:{org_id }",relation ="organization",object_key =f"membership:{mem_id }",),AuthzTupleSpec (user_key =f"membership:{mem_id }",relation ="member_self",object_key =f"membership:{mem_id }",),AuthzTupleSpec (user_key =f"organization:{org_id }",relation ="organization",object_key =f"subscription:{sub_id }",),],)
            await uow .commit ()
            return record 
    async def login (self ,*,email :str ,password :str )->LoginResult :
        async with self ._uow as uow :
            await uow .set_tenant_context (None ,bypass_rls =True ,actor_type ="system")
            record =await uow .identities .get_local_advisor_by_email (email )
        stored_hash =(record .password_hash if record is not None and record .password_hash else DUMMY_PASSWORD_HASH )
        password_ok =await verify_password_async (password ,stored_hash )
        if record is None or not password_ok :
            raise InvalidCredentialsError ("Invalid email or password.")
        principal =AuthPrincipal (identity_id =record .identity_id ,organization_id =record .organization_id ,subscription_id =record .subscription_id ,membership_id =record .membership_id ,email =record .email ,)
        return LoginResult (access_token =create_access_token (principal ),principal =principal ,session =record ,)
    async def issue_session_for_verified_email (self ,email :str )->LoginResult :
        async with self ._uow as uow :
            await uow .set_tenant_context (None ,bypass_rls =True ,actor_type ="system")
            record =await uow .identities .get_local_advisor_by_email (email )
        if record is None :
            raise AuthenticationError ("No matching v2 advisor account found.")
        principal =AuthPrincipal (identity_id =record .identity_id ,organization_id =record .organization_id ,subscription_id =record .subscription_id ,membership_id =record .membership_id ,email =record .email ,)
        return LoginResult (access_token =create_access_token (principal ),principal =principal ,session =record ,)
    async def get_me (self ,principal :AuthPrincipal )->AdvisorSessionRecord :
        async with self ._uow as uow :
            await uow .set_tenant_context (principal .organization_id ,actor_id =principal .actor_id ,actor_type =principal .actor_type ,)
            record =await uow .identities .get_advisor_session_by_membership (organization_id =principal .organization_id ,membership_id =principal .membership_id ,subscription_id =principal .subscription_id ,)
            if record is None :
                raise AuthenticationError ("Session is no longer active.")
            return record 
    async def forgot_password (self ,*,email :str ,now :datetime )->None :
        email_payload :dict [str ,str ]|None =None 
        async with self ._uow as uow :
            await uow .set_tenant_context (None ,bypass_rls =True ,actor_type ="system")
            record =await uow .identities .get_local_advisor_by_email (email )
            if record is not None :
                raw_token =secrets .token_urlsafe (32 )
                expires_at =now +timedelta (minutes =RESET_TOKEN_TTL_MINUTES )
                await uow .identities .replace_password_reset_token (identity_id =record .identity_id ,token_hash =_hash_reset_token (raw_token ),expires_at =expires_at ,)
                await uow .commit ()
                reset_link =f"{settings .FRONTEND_URL }/reset-password?token={raw_token }"
                email_payload ={"to":record .email ,"subject":"Reset your Orbit password","body":(f"Hi {record .display_name },\n\n" "We received a request to reset your Orbit password. " f"Use the link below within {RESET_TOKEN_TTL_MINUTES } minutes:\n\n" f"{reset_link }\n\n" "If you did not request this, you can safely ignore this email."),}
        if email_payload is not None :
            await asyncio .to_thread (send_email ,**email_payload )
    async def validate_reset_token (self ,*,raw_token :str ,now :datetime )->None :
        async with self ._uow as uow :
            await uow .set_tenant_context (None ,bypass_rls =True ,actor_type ="system")
            valid =await uow .identities .is_reset_token_valid (token_hash =_hash_reset_token (raw_token ),now =now ,)
        if not valid :
            raise InvalidResetTokenError ("This reset link is invalid or has expired.")
    async def reset_password (self ,*,raw_token :str ,new_password :str ,now :datetime )->None :
        new_hash =await hash_password_async (new_password )
        async with self ._uow as uow :
            await uow .set_tenant_context (None ,bypass_rls =True ,actor_type ="system")
            identity_id =await uow .identities .consume_reset_token_and_update_password (token_hash =_hash_reset_token (raw_token ),new_password_hash =new_hash ,now =now ,)
            if identity_id is None :
                raise InvalidResetTokenError ("This reset link is invalid or has expired.")
            await uow .commit ()

# === /home/lugia/code/soen490/orbit/backend/app/services/availability.py ===
import calendar 
from collections import defaultdict 
from datetime import date ,datetime ,timedelta 
from zoneinfo import ZoneInfo 
from app .domain .entities import AvailabilityOverride ,AvailabilityRule ,MeetingType 
from app .domain .structs import BookableSlot ,DailyAvailabilitySummary ,TimeWindow 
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
        rules_by_dow :dict [int ,list [AvailabilityRule ]]=defaultdict (list )
        for rule in rules :
            if rule .is_active :
                rules_by_dow [rule .day_of_week ].append (rule )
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
                pg_dow =(current_date .weekday ()+1 )%7 
                daily_windows =[]
                for rule in rules_by_dow [pg_dow ]:
                    if current_date <rule .valid_from :
                        continue 
                    if rule .valid_until is not None and current_date >rule .valid_until :
                        continue 
                    tz =ZoneInfo (rule .timezone )
                    local_start =datetime .combine (current_date ,rule .start_time ,tzinfo =tz )
                    local_end =datetime .combine (current_date ,rule .end_time ,tzinfo =tz )
                    daily_windows .append (TimeWindow (local_start ,local_end ))
            partial_blackouts =[ov .custom_window for ov in todays_overrides if not ov .is_available and ov .custom_window is not None ]
            for win in daily_windows :
                working_windows .extend (win .subtract_many (partial_blackouts ))
            current_date +=timedelta (days =1 )
        working_windows .sort (key =lambda w :(w .start_at ,w .end_at ))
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
        slots .sort (key =lambda s :s .start_at )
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

# === /home/lugia/code/soen490/orbit/backend/app/services/booking_emails.py ===
"""Client and advisor email notices for Orbit meeting bookings and reschedules."""
from __future__ import annotations 
from datetime import datetime 
from zoneinfo import ZoneInfo ,ZoneInfoNotFoundError 
from app .core .config import settings 
from app .observability .logging_config import get_logger 
from app .services .email import send_email 
logger =get_logger (__name__ )
DEFAULT_TIME_ZONE =ZoneInfo ("America/Toronto")
def _resolve_tz (tz_name :str |None )->ZoneInfo :
    if not tz_name :
        return DEFAULT_TIME_ZONE 
    try :
        return ZoneInfo (tz_name )
    except ZoneInfoNotFoundError ,ValueError :
        return DEFAULT_TIME_ZONE 
def _format_start (start :datetime ,tz_name :str |None =None )->str :
    return start .astimezone (_resolve_tz (tz_name )).strftime ("%A, %B %d, %Y at %I:%M %p %Z")
def _body (intro :str ,start :datetime ,*,timezone :str |None =None ,meeting_url :str |None =None ,manage_url :str |None =None ,)->str :
    lines =[intro ,"",f"When: {_format_start (start ,timezone )}"]
    if meeting_url :
        lines .append (f"Meeting link: {meeting_url }")
    if manage_url :
        lines .extend (["",f"Need a different time? Manage your booking here: {manage_url }"])
    return "\n".join (lines )
def _send (to :str ,subject :str ,body :str ,kind :str )->None :
    if not settings .RESEND_API_KEY and not settings .SMTP_HOST :
        logger .warning ("%s email not sent because no email provider is configured.",kind )
        return 
    try :
        send_email (to ,subject ,body )
    except Exception :
        logger .exception ("Could not send %s email",kind )
def send_booking_confirmation (*,to :str ,recipient_name :str ,start :datetime ,timezone :str |None =None ,meeting_url :str |None =None ,manage_url :str |None =None ,)->None :
    _send (to ,"Your meeting is confirmed",_body (f"Hi {recipient_name }, your meeting is confirmed.",start ,timezone =timezone ,meeting_url =meeting_url ,manage_url =manage_url ,),"booking confirmation",)
def send_cancellation_notice (*,to :str ,recipient_name :str ,start :datetime ,timezone :str |None =None ,reason :str |None =None ,)->None :
    lines =[f"Hi {recipient_name }, your meeting has been cancelled.","",f"Originally scheduled for: {_format_start (start ,timezone )}",]
    if reason :
        lines .append (f"Reason: {reason }")
    _send (to ,"Your meeting was cancelled","\n".join (lines ),"cancellation notice")
def send_advisor_cancellation_notice (*,advisor_email :str ,advisor_name :str ,client_name :str ,client_email :str |None ,start :datetime ,advisor_timezone :str |None =None ,reason :str |None =None ,)->None :
    client_line =(f"Client: {client_name } ({client_email })"if client_email else f"Client: {client_name }")
    lines =[f"Hi {advisor_name },","","A client cancelled their meeting with you.",client_line ,f"Originally scheduled for: {_format_start (start ,advisor_timezone )}",]
    if reason :
        lines .append (f"Reason: {reason }")
    _send (advisor_email ,"A client cancelled a meeting","\n".join (lines ),"advisor cancellation notice",)
def send_reschedule_notice (*,to :str ,recipient_name :str ,new_start :datetime ,timezone :str |None =None ,meeting_url :str |None =None ,manage_url :str |None =None ,)->None :
    _send (to ,"Your meeting was rescheduled",_body (f"Hi {recipient_name }, your meeting has been rescheduled.",new_start ,timezone =timezone ,meeting_url =meeting_url ,manage_url =manage_url ,),"reschedule notice",)
def send_advisor_booking_notice (*,advisor_email :str ,advisor_name :str ,client_name :str ,client_email :str ,start :datetime ,advisor_timezone :str |None =None ,meeting_url :str |None =None ,rescheduled :bool =False ,)->None :
    subject =("A client rescheduled a meeting"if rescheduled else "A client booked a meeting")
    intro =("A client rescheduled their meeting with you."if rescheduled else "A client booked a meeting with you.")
    lines =[f"Hi {advisor_name },","",intro ,f"Client: {client_name } ({client_email })",f"When: {_format_start (start ,advisor_timezone )}",]
    if meeting_url :
        lines .append (f"Meeting link: {meeting_url }")
    _send (advisor_email ,subject ,"\n".join (lines ),"advisor reschedule notice"if rescheduled else "advisor booking notice",)

# === /home/lugia/code/soen490/orbit/backend/app/services/clients.py ===
from __future__ import annotations 
from datetime import date ,datetime 
from uuid import UUID ,uuid7 
from app .dependencies .authentication import AuthPrincipal 
from app .domain .authorization import AbstractAuthorizer ,PrimaryAdvisorAuthorizer 
from app .domain .entities import AuthzTupleSpec ,Client 
from app .domain .enums import ClientStatus ,OnboardingStage 
from app .domain .exceptions import ValidationDomainError 
from app .domain .uow import AbstractUnitOfWork 
UNSET =object ()
class ClientService :
    def __init__ (self ,uow :AbstractUnitOfWork ,authorizer :AbstractAuthorizer |None =None ,)->None :
        self ._uow =uow 
        self ._authorizer =authorizer or PrimaryAdvisorAuthorizer ()
    async def list_clients (self ,principal :AuthPrincipal ,*,limit :int =50 ,offset :int =0 ,)->list [Client ]:
        async with self ._uow as uow :
            await uow .set_tenant_context (principal .organization_id ,actor_id =principal .actor_id ,actor_type =principal .actor_type ,)
            return await uow .clients .list_by_subscription (principal .organization_id ,principal .subscription_id ,advisor_membership_id =principal .membership_id ,limit =limit ,offset =offset ,)
    async def get_client (self ,principal :AuthPrincipal ,*,client_id :UUID ,)->Client :
        async with self ._uow as uow :
            await uow .set_tenant_context (principal .organization_id ,actor_id =principal .actor_id ,actor_type =principal .actor_type ,)
            client =await uow .clients .get_by_id (principal .organization_id ,principal .subscription_id ,client_id ,)
            return await self ._authorizer .require_client_access (actor_membership_id =principal .membership_id ,organization_id =principal .organization_id ,client =client ,relation ="can_view",)
    async def create_client (self ,principal :AuthPrincipal ,*,display_name :str ,email :str |None =None ,phone :str |None =None ,address :str |None =None ,date_of_birth :date |None =None ,occupation :str |None =None ,onboarding_stage :OnboardingStage |None =None ,)->Client :
        client =Client (id =uuid7 (),organization_id =principal .organization_id ,subscription_id =principal .subscription_id ,display_name =display_name ,email =email ,phone =phone ,address =address ,date_of_birth =date_of_birth ,occupation =occupation ,onboarding_stage =onboarding_stage ,primary_advisor_membership_id =principal .membership_id ,status =ClientStatus .ACTIVE ,)
        async with self ._uow as uow :
            await uow .set_tenant_context (principal .organization_id ,actor_id =principal .actor_id ,actor_type =principal .actor_type ,)
            await uow .clients .add (client )
            await uow .outbox .enqueue_tuple_upserts (organization_id =principal .organization_id ,aggregate_type ="client",aggregate_id =client .id ,tuples =self ._client_structural_tuples (client ),)
            await uow .commit ()
            return client 
    async def update_client (self ,principal :AuthPrincipal ,*,client_id :UUID ,display_name :str |None =None ,email :str |object =UNSET ,phone :str |object =UNSET ,address :str |object =UNSET ,date_of_birth :date |object =UNSET ,occupation :str |object =UNSET ,onboarding_stage :OnboardingStage |object =UNSET ,last_contacted_at :datetime |object =UNSET ,status :ClientStatus |None =None ,)->Client :
        async with self ._uow as uow :
            await uow .set_tenant_context (principal .organization_id ,actor_id =principal .actor_id ,actor_type =principal .actor_type ,)
            fetched =await uow .clients .get_by_id (principal .organization_id ,principal .subscription_id ,client_id ,for_update =True ,)
            client =await self ._authorizer .require_client_access (actor_membership_id =principal .membership_id ,organization_id =principal .organization_id ,client =fetched ,relation ="can_edit",)
            if display_name is not None :
                client .display_name =display_name .strip ()
            if email is not UNSET :
                client .email =str (email ).strip ().lower ()if email else None 
            if phone is not UNSET :
                client .phone =str (phone ).strip ()if phone else None 
            if address is not UNSET :
                client .address =str (address ).strip ()if address else None 
            if date_of_birth is not UNSET :
                client .date_of_birth =date_of_birth 
            if occupation is not UNSET :
                client .occupation =str (occupation ).strip ()if occupation else None 
            if onboarding_stage is not UNSET :
                client .onboarding_stage =onboarding_stage 
            if last_contacted_at is not UNSET :
                client .last_contacted_at =last_contacted_at 
            if status is not None :
                if status ==ClientStatus .DELETED :
                    raise ValidationDomainError ("Cannot set status='deleted' via update; use DELETE /clients/{client_id}.")
                client .status =status 
            client .__post_init__ ()
            await uow .clients .save (client )
            await uow .commit ()
            return client 
    async def delete_client (self ,principal :AuthPrincipal ,*,client_id :UUID ,now :datetime ,)->Client :
        async with self ._uow as uow :
            await uow .set_tenant_context (principal .organization_id ,actor_id =principal .actor_id ,actor_type =principal .actor_type ,)
            fetched =await uow .clients .get_by_id (principal .organization_id ,principal .subscription_id ,client_id ,for_update =True ,)
            client =await self ._authorizer .require_client_access (actor_membership_id =principal .membership_id ,organization_id =principal .organization_id ,client =fetched ,relation ="can_delete",)
            client .soft_delete (now =now )
            await uow .clients .save (client )
            await uow .outbox .enqueue_tuple_revocations (organization_id =principal .organization_id ,aggregate_type ="client",aggregate_id =client .id ,tuples =self ._client_structural_tuples (client ),)
            await uow .commit ()
            return client 
    @staticmethod 
    def _client_structural_tuples (client :Client )->list [AuthzTupleSpec ]:
        tuples =[AuthzTupleSpec (user_key =f"subscription:{client .subscription_id }",relation ="subscription",object_key =f"client:{client .id }",)]
        if client .primary_advisor_membership_id is not None :
            tuples .append (AuthzTupleSpec (user_key =f"membership:{client .primary_advisor_membership_id }",relation ="primary_advisor",object_key =f"client:{client .id }",))
        return tuples

# === /home/lugia/code/soen490/orbit/backend/app/services/email.py ===
import logging 
import smtplib 
from email .message import EmailMessage 
import resend 
from app .core .config import settings 
logger =logging .getLogger (__name__ )
_SMTP_DELIVERY_ERRORS =(smtplib .SMTPException ,OSError ,ValueError )
def send_email (to :str ,subject :str ,body :str )->None :
    """Send an email using Resend or SMTP.

    Resend is preferred when RESEND_API_KEY is configured.
    SMTP is used as a fallback when Resend is unavailable or rejects a message.
    If neither is configured, log a warning without recording message contents.
    """
    if settings .RESEND_API_KEY :
        resend .api_key =settings .RESEND_API_KEY 
        try :
            resend .Emails .send ({"from":settings .RESEND_FROM_EMAIL ,"to":[to ],"subject":subject ,"text":body ,})
            logger .info ("Email accepted by Resend.")
            return 
        except resend .exceptions .ResendError :
            logger .error ("Failed to send email through Resend.")
            if not settings .SMTP_HOST :
                return 
            logger .warning ("Trying configured SMTP fallback after Resend failed.")
    if settings .SMTP_HOST :
        message =EmailMessage ()
        message ["From"]=settings .SMTP_FROM 
        message ["To"]=to 
        message ["Subject"]=subject 
        message .set_content (body )
        try :
            with smtplib .SMTP (settings .SMTP_HOST ,settings .SMTP_PORT ,timeout =10 ,)as smtp :
                smtp .starttls ()
                if settings .SMTP_USERNAME and settings .SMTP_PASSWORD :
                    smtp_password ="".join (settings .SMTP_PASSWORD .split ())
                    smtp .login (settings .SMTP_USERNAME ,smtp_password )
                smtp .send_message (message )
            logger .info ("Email accepted by SMTP.")
        except _SMTP_DELIVERY_ERRORS :
            logger .error ("Failed to send email through SMTP.")
        return 
    logger .warning ("No email provider configured; email was not sent.")

# === /home/lugia/code/soen490/orbit/backend/app/services/feature_flags.py ===
from __future__ import annotations 
import hashlib 
import json 
import os 
import re 
from pathlib import Path 
from typing import TypedDict 
from uuid import UUID 
from anyio import Path as AsyncPath 
from app .core .config import settings 
from app .domain .exceptions import ResourceNotFoundError ,ValidationDomainError 
from app .domain .structs import (FeatureFlagOverride ,FeatureFlagRecord ,FlagEvaluation ,FlagTargetType ,)
from app .domain .uow import AbstractUnitOfWork 
TRUE_VALUES ={"1","true","yes","on"}
FLAG_NAME_PATTERN =re .compile (r"^[a-z0-9][a-z0-9_-]{0,126}$")
VALID_TARGET_TYPES :tuple [FlagTargetType ,...]=("organization","identity")
MAX_SALT_LENGTH =64 
def validate_flag_name (name :str )->str :
    clean =name .strip ()
    if not FLAG_NAME_PATTERN .fullmatch (clean ):
        raise ValidationDomainError (f"Invalid feature flag name '{name }': must match ^[a-z0-9][a-z0-9_-]{{0,126}}$.")
    return clean 
def parse_env_overrides (raw :str |None =None )->dict [str ,bool ]:
    """Optional dev override via FEATURE_FLAG_OVERRIDES='use_v2_workspace=true'."""
    value =raw if raw is not None else os .getenv ("FEATURE_FLAG_OVERRIDES","")
    overrides :dict [str ,bool ]={}
    for entry in value .split (","):
        if "="not in entry :
            continue 
        name ,flag_val =entry .split ("=",1 )
        clean_name =name .strip ()
        if clean_name :
            overrides [clean_name ]=flag_val .strip ().lower ()in TRUE_VALUES 
    return overrides 
def parse_rollout_overrides (raw :str |None =None )->dict [str ,int ]:
    """Optional dev A/B rollout override via FEATURE_FLAG_ROLLOUT_OVERRIDES='demo-ab=50'."""
    value =raw if raw is not None else os .getenv ("FEATURE_FLAG_ROLLOUT_OVERRIDES","")
    overrides :dict [str ,int ]={}
    for entry in value .split (","):
        if "="not in entry :
            continue 
        name ,raw_pct =entry .split ("=",1 )
        clean_name =name .strip ()
        clean_pct =raw_pct .strip ()
        if clean_name and clean_pct .isdigit ():
            pct =int (clean_pct )
            if 0 <=pct <=100 :
                overrides [clean_name ]=pct 
    return overrides 
def compute_bucket (flag_name :str ,subject_key :str ,*,salt :str ="")->int :
    """Deterministic salted hash mapping (flag_name, salt, subject_key) uniformly to [0, 99]."""
    raw_key =(f"{flag_name }:{salt }:{subject_key }"if salt else f"{flag_name }:{subject_key }")
    digest =hashlib .sha256 (raw_key .encode ("utf-8")).digest ()
    return int .from_bytes (digest [:8 ],"big")%100 
def evaluate_record (record :FeatureFlagRecord |None ,*,flag_name :str ,subject_key :str |None ,identity_override :bool |None =None ,organization_override :bool |None =None ,)->FlagEvaluation :
    """
    Precedence:
    1. Missing record or enabled=False -> global kill switch ("A", False)
    2. identity_override               -> explicit per-user targeting
    3. organization_override           -> explicit per-tenant targeting
    4. rollout_percent                 -> salted deterministic bucket
    """
    if record is None or not record .enabled :
        return FlagEvaluation (name =flag_name ,enabled =False ,variant ="A")
    if identity_override is not None :
        return FlagEvaluation (name =flag_name ,enabled =identity_override ,variant ="B"if identity_override else "A",)
    if organization_override is not None :
        return FlagEvaluation (name =flag_name ,enabled =organization_override ,variant ="B"if organization_override else "A",)
    if record .rollout_percent <=0 :
        return FlagEvaluation (name =flag_name ,enabled =False ,variant ="A")
    if record .rollout_percent >=100 :
        return FlagEvaluation (name =flag_name ,enabled =True ,variant ="B")
    if not subject_key :
        return FlagEvaluation (name =flag_name ,enabled =False ,variant ="A")
    in_treatment =(compute_bucket (flag_name ,subject_key ,salt =record .salt )<record .rollout_percent )
    return FlagEvaluation (name =flag_name ,enabled =in_treatment ,variant ="B"if in_treatment else "A",)
def _index_overrides (overrides :list [FeatureFlagOverride ],)->tuple [dict [str ,bool ],dict [str ,bool ]]:
    identity_map :dict [str ,bool ]={}
    org_map :dict [str ,bool ]={}
    for ov in overrides :
        if ov .target_type =="identity":
            identity_map [ov .flag_name ]=ov .enabled 
        elif ov .target_type =="organization":
            org_map [ov .flag_name ]=ov .enabled 
    return identity_map ,org_map 
class _SetEnabledKwargs (TypedDict ,total =False ):
    rollout_percent :int 
    salt :str 
    description :str |None 
    updated_by :str 
class FeatureFlagService :
    def __init__ (self ,uow :AbstractUnitOfWork )->None :
        self ._uow =uow 
    async def seed_from_config (self ,path :Path =settings .TOGGLES_CONFIG_PATH )->int :
        async_path =AsyncPath (path )
        if not await async_path .exists ():
            return 0 
        raw =await async_path .read_text (encoding ="utf-8")
        flags =json .loads (raw ).get ("flags",[])
        if not flags :
            return 0 
        for flag in flags :
            validate_flag_name (str (flag .get ("name","")))
            pct =flag .get ("rollout_percent")
            if pct is not None and not (0 <=int (pct )<=100 ):
                raise ValidationDomainError (f"Invalid rollout_percent for flag '{flag .get ('name')}': must be 0..100.")
            salt =str (flag .get ("salt")or "")
            if len (salt )>MAX_SALT_LENGTH :
                raise ValidationDomainError (f"Salt for flag '{flag .get ('name')}' exceeds {MAX_SALT_LENGTH } characters.")
        async with self ._uow as uow :
            await uow .set_tenant_context (None ,bypass_rls =True ,actor_type ="system")
            inserted =await uow .feature_flags .seed_missing (flags )
            await uow .commit ()
            return inserted 
    async def evaluate_all (self ,*,subject_key :str |None =None ,organization_id :UUID |None =None ,identity_id :UUID |None =None ,)->dict [str ,FlagEvaluation ]:
        async with self ._uow as uow :
            records =await uow .feature_flags .get_all_records ()
            overrides =await uow .feature_flags .get_overrides_for_subject (organization_id =organization_id ,identity_id =identity_id ,)
        identity_map ,org_map =_index_overrides (overrides )
        env_bool =parse_env_overrides ()
        env_rollout =parse_rollout_overrides ()
        by_name :dict [str ,FeatureFlagRecord ]={r .name :r for r in records }
        for name ,enabled in env_bool .items ():
            by_name [name ]=FeatureFlagRecord (name =name ,enabled =enabled ,rollout_percent =100 if enabled else 0 ,salt =by_name [name ].salt if name in by_name else "",description =by_name [name ].description if name in by_name else None ,)
        for name ,pct in env_rollout .items ():
            by_name [name ]=FeatureFlagRecord (name =name ,enabled =True ,rollout_percent =pct ,salt =by_name [name ].salt if name in by_name else "",description =by_name [name ].description if name in by_name else None ,)
        results :dict [str ,FlagEvaluation ]={}
        for name ,rec in sorted (by_name .items ()):
            is_env_overridden =name in env_bool or name in env_rollout 
            results [name ]=evaluate_record (rec ,flag_name =name ,subject_key =subject_key ,identity_override =None if is_env_overridden else identity_map .get (name ),organization_override =None if is_env_overridden else org_map .get (name ),)
        return results 
    async def evaluate (self ,name :str ,*,subject_key :str |None =None ,organization_id :UUID |None =None ,identity_id :UUID |None =None ,)->FlagEvaluation :
        rollout_overrides =parse_rollout_overrides ()
        bool_overrides =parse_env_overrides ()
        if name in rollout_overrides :
            async with self ._uow as uow :
                existing =await uow .feature_flags .get_by_name (name )
            record :FeatureFlagRecord |None =FeatureFlagRecord (name =name ,enabled =True ,rollout_percent =rollout_overrides [name ],salt =existing .salt if existing is not None else "",description =existing .description if existing is not None else None ,)
            return evaluate_record (record ,flag_name =name ,subject_key =subject_key )
        if name in bool_overrides :
            enabled =bool_overrides [name ]
            record =FeatureFlagRecord (name =name ,enabled =enabled ,rollout_percent =100 if enabled else 0 )
            return evaluate_record (record ,flag_name =name ,subject_key =subject_key )
        async with self ._uow as uow :
            record =await uow .feature_flags .get_by_name (name )
            overrides =(await uow .feature_flags .get_overrides_for_subject (organization_id =organization_id ,identity_id =identity_id ,flag_name =name ,)if record is not None and record .enabled else [])
        identity_map ,org_map =_index_overrides (overrides )
        return evaluate_record (record ,flag_name =name ,subject_key =subject_key ,identity_override =identity_map .get (name ),organization_override =org_map .get (name ),)
    async def get_all (self ,*,subject_key :str |None =None ,organization_id :UUID |None =None ,identity_id :UUID |None =None ,)->dict [str ,bool ]:
        if (subject_key is not None or organization_id is not None or identity_id is not None ):
            evaluated =await self .evaluate_all (subject_key =subject_key ,organization_id =organization_id ,identity_id =identity_id ,)
            return {name :ev .enabled for name ,ev in evaluated .items ()}
        async with self ._uow as uow :
            flags =await uow .feature_flags .get_all ()
        return {**flags ,**parse_env_overrides ()}
    async def is_enabled (self ,name :str ,*,subject_key :str |None =None ,organization_id :UUID |None =None ,identity_id :UUID |None =None ,)->bool :
        if (subject_key is not None or organization_id is not None or identity_id is not None ):
            return (await self .evaluate (name ,subject_key =subject_key ,organization_id =organization_id ,identity_id =identity_id ,)).enabled 
        return (await self .get_all ()).get (name ,False )
    async def set_flag (self ,name :str ,enabled :bool ,*,rollout_percent :int |None =None ,salt :str |None =None ,description :str |None =None ,changed_by :str |None =None ,)->None :
        clean_name =validate_flag_name (name )
        if rollout_percent is not None and not (0 <=rollout_percent <=100 ):
            raise ValidationDomainError ("rollout_percent must be between 0 and 100.")
        if salt is not None and len (salt )>MAX_SALT_LENGTH :
            raise ValidationDomainError (f"salt must be at most {MAX_SALT_LENGTH } characters.")
        actor =changed_by or "cli"
        async with self ._uow as uow :
            await uow .set_tenant_context (None ,bypass_rls =True ,actor_id =actor ,actor_type ="platform",)
            repo_kwargs :_SetEnabledKwargs ={"description":description ,"updated_by":actor ,}
            if rollout_percent is not None :
                repo_kwargs ["rollout_percent"]=rollout_percent 
            if salt is not None :
                repo_kwargs ["salt"]=salt 
            await uow .feature_flags .set_enabled (clean_name ,enabled ,**repo_kwargs )
            await uow .commit ()
    async def set_override (self ,flag_name :str ,*,target_type :FlagTargetType ,target_id :UUID ,enabled :bool ,reason :str |None =None ,changed_by :str |None =None ,)->None :
        clean_name =validate_flag_name (flag_name )
        if target_type not in VALID_TARGET_TYPES :
            raise ValidationDomainError (f"Invalid target_type '{target_type }': expected one of {VALID_TARGET_TYPES }.")
        actor =changed_by or "cli"
        async with self ._uow as uow :
            await uow .set_tenant_context (None ,bypass_rls =True ,actor_id =actor ,actor_type ="platform",)
            if await uow .feature_flags .get_by_name (clean_name )is None :
                raise ResourceNotFoundError (f"Feature flag '{clean_name }' not found.")
            await uow .feature_flags .set_override (clean_name ,target_type =target_type ,target_id =target_id ,enabled =enabled ,reason =reason ,updated_by =actor ,)
            await uow .commit ()
    async def remove_override (self ,flag_name :str ,*,target_type :FlagTargetType ,target_id :UUID ,changed_by :str |None =None ,)->bool :
        clean_name =validate_flag_name (flag_name )
        if target_type not in VALID_TARGET_TYPES :
            raise ValidationDomainError (f"Invalid target_type '{target_type }': expected one of {VALID_TARGET_TYPES }.")
        actor =changed_by or "cli"
        async with self ._uow as uow :
            await uow .set_tenant_context (None ,bypass_rls =True ,actor_id =actor ,actor_type ="platform",)
            deleted =await uow .feature_flags .delete_override (clean_name ,target_type =target_type ,target_id =target_id ,)
            await uow .commit ()
            return deleted

# === /home/lugia/code/soen490/orbit/backend/app/services/financial_snapshots.py ===
from __future__ import annotations 
from collections .abc import Sequence 
from datetime import date ,datetime 
from decimal import Decimal 
from typing import Any 
from uuid import UUID ,uuid7 
from app .dependencies .authentication import AuthPrincipal 
from app .domain .authorization import AbstractAuthorizer ,PrimaryAdvisorAuthorizer 
from app .domain .entities import (ClientAsset ,ClientDebt ,ClientExpense ,ClientFinancialSnapshot ,ClientFinancialSummary ,ClientIncome ,)
from app .domain .enums import CashFlowFrequency ,FinancialSnapshotStatus ,RiskTolerance 
from app .domain .exceptions import (DraftSnapshotAlreadyExistsError ,FinancialSnapshotNotFoundError ,)
from app .domain .structs import (FinancialSnapshotBundle ,FinancialSnapshotTotals ,PeriodTotals ,)
from app .domain .uow import AbstractUnitOfWork 
from app .services .actionable_issues import calculate_actionable_issues 
UNSET =object ()
_ANNUAL_MULTIPLIERS :dict [CashFlowFrequency ,Decimal ]={CashFlowFrequency .WEEKLY :Decimal (52 ),CashFlowFrequency .MONTHLY :Decimal (12 ),CashFlowFrequency .ANNUALLY :Decimal (1 ),}
_TWO_DP =Decimal ("0.01")
def _period_totals (annual :Decimal )->PeriodTotals :
    return PeriodTotals (weekly_total =(annual /Decimal (52 )).quantize (_TWO_DP ),monthly_total =(annual /Decimal (12 )).quantize (_TWO_DP ),annual_total =annual .quantize (_TWO_DP ),)
def compute_snapshot_totals (*,expenses :Sequence [ClientExpense ],incomes :Sequence [ClientIncome ],assets :Sequence [ClientAsset ],debts :Sequence [ClientDebt ],)->FinancialSnapshotTotals :
    expense_annual =sum ((item .amount *_ANNUAL_MULTIPLIERS [item .frequency ]for item in expenses ),Decimal (0 ),)
    income_annual =sum ((item .amount *_ANNUAL_MULTIPLIERS [item .frequency ]for item in incomes ),Decimal (0 ),)
    assets_total =sum ((item .value for item in assets ),Decimal (0 )).quantize (_TWO_DP )
    debts_total =sum ((item .balance for item in debts ),Decimal (0 )).quantize (_TWO_DP )
    return FinancialSnapshotTotals (expenses =_period_totals (expense_annual ),income =_period_totals (income_annual ),revenue =_period_totals (income_annual -expense_annual ),assets_total =assets_total ,debts_total =debts_total ,net_worth =(assets_total -debts_total ).quantize (_TWO_DP ),)
class FinancialSnapshotService :
    def __init__ (self ,uow :AbstractUnitOfWork ,authorizer :AbstractAuthorizer |None =None ,)->None :
        self ._uow =uow 
        self ._authorizer =authorizer or PrimaryAdvisorAuthorizer ()
    async def get_summary (self ,principal :AuthPrincipal ,*,client_id :UUID )->ClientFinancialSummary |None :
        async with self ._uow as uow :
            await self ._require_client (uow ,principal ,client_id ,relation ="can_view")
            return await uow .financials .get_active_summary (principal .organization_id ,principal .subscription_id ,client_id )
    async def upsert_summary (self ,principal :AuthPrincipal ,*,client_id :UUID ,annual_income :Decimal |None |object =UNSET ,risk_tolerance :RiskTolerance |None |object =UNSET ,target_retirement_age :int |None |object =UNSET ,)->ClientFinancialSummary :
        async with self ._uow as uow :
            await self ._require_client (uow ,principal ,client_id ,relation ="can_edit",for_update =True )
            current =await uow .financials .get_active_summary (principal .organization_id ,principal .subscription_id ,client_id ,for_update =True ,)
            summary =current or ClientFinancialSummary (id =uuid7 (),organization_id =principal .organization_id ,subscription_id =principal .subscription_id ,client_id =client_id ,)
            if annual_income is not UNSET :
                summary .annual_income =annual_income 
            if risk_tolerance is not UNSET :
                summary .risk_tolerance =risk_tolerance 
            if target_retirement_age is not UNSET :
                summary .target_retirement_age =target_retirement_age 
            summary .__post_init__ ()
            await uow .financials .upsert_summary (summary )
            await uow .commit ()
            return summary 
    async def list_snapshots (self ,principal :AuthPrincipal ,*,client_id :UUID ,limit :int =50 ,offset :int =0 ,)->list [ClientFinancialSnapshot ]:
        async with self ._uow as uow :
            await self ._require_client (uow ,principal ,client_id ,relation ="can_view")
            return await uow .financials .list_snapshots_by_client (principal .organization_id ,principal .subscription_id ,client_id ,limit =limit ,offset =offset ,)
    async def get_latest_snapshot (self ,principal :AuthPrincipal ,*,client_id :UUID )->FinancialSnapshotBundle :
        async with self ._uow as uow :
            await self ._require_client (uow ,principal ,client_id ,relation ="can_view")
            snapshot =await uow .financials .get_latest_snapshot (principal .organization_id ,principal .subscription_id ,client_id )
            if snapshot is None :
                raise FinancialSnapshotNotFoundError ("Client has no financial snapshots yet.")
            return await self ._load_bundle (uow ,snapshot )
    async def get_snapshot (self ,principal :AuthPrincipal ,*,client_id :UUID ,snapshot_id :UUID ,)->FinancialSnapshotBundle :
        async with self ._uow as uow :
            await self ._require_client (uow ,principal ,client_id ,relation ="can_view")
            snapshot =await uow .financials .get_snapshot_by_id (principal .organization_id ,principal .subscription_id ,client_id ,snapshot_id ,)
            if snapshot is None :
                raise FinancialSnapshotNotFoundError ("Financial snapshot not found.")
            return await self ._load_bundle (uow ,snapshot )
    async def create_draft_snapshot (self ,principal :AuthPrincipal ,*,client_id :UUID ,as_of_date :date |None =None ,label :str |None =None ,annual_income :Decimal |None =None ,risk_tolerance :RiskTolerance |None =None ,target_retirement_age :int |None =None ,clone_from_latest :bool =False ,expenses_input :list [tuple [str ,Decimal ,CashFlowFrequency ]]|None =None ,incomes_input :list [tuple [str ,Decimal ,CashFlowFrequency ]]|None =None ,assets_input :list [tuple [str ,Decimal ]]|None =None ,debts_input :list [tuple [str ,Decimal ,Decimal ]]|None =None ,now :datetime ,)->FinancialSnapshotBundle :
        async with self ._uow as uow :
            await self ._require_client (uow ,principal ,client_id ,relation ="can_edit",for_update =True )
            existing_draft =await uow .financials .get_active_draft (principal .organization_id ,principal .subscription_id ,client_id ,for_update =True ,)
            if existing_draft is not None :
                raise DraftSnapshotAlreadyExistsError ("Client already has an active draft financial snapshot.")
            latest =(await uow .financials .get_latest_snapshot (principal .organization_id ,principal .subscription_id ,client_id )if clone_from_latest else None )
            summary =await uow .financials .get_active_summary (principal .organization_id ,principal .subscription_id ,client_id )
            next_version =await uow .financials .get_next_version_number (principal .organization_id ,principal .subscription_id ,client_id )
            snapshot =ClientFinancialSnapshot (id =uuid7 (),organization_id =principal .organization_id ,subscription_id =principal .subscription_id ,client_id =client_id ,version_number =next_version ,as_of_date =as_of_date or now .date (),label =label ,annual_income =(annual_income if annual_income is not None else (summary .annual_income if summary else None )),risk_tolerance =(risk_tolerance if risk_tolerance is not None else (summary .risk_tolerance if summary else None )),target_retirement_age =(target_retirement_age if target_retirement_age is not None else (summary .target_retirement_age if summary else None )),created_by_membership_id =principal .membership_id ,status =FinancialSnapshotStatus .DRAFT ,)
            await uow .financials .add_snapshot (snapshot )
            if clone_from_latest and latest is not None and expenses_input is None :
                (prev_exp ,prev_inc ,prev_ass ,prev_deb ,)=await uow .financials .get_snapshot_items (principal .organization_id ,principal .subscription_id ,client_id ,latest .id ,)
                expenses_input =[(x .description ,x .amount ,x .frequency )for x in prev_exp ]
                incomes_input =[(x .description ,x .amount ,x .frequency )for x in prev_inc ]
                assets_input =[(x .description ,x .value )for x in prev_ass ]
                debts_input =[(x .description ,x .balance ,x .interest_rate )for x in prev_deb ]
            expenses ,incomes ,assets ,debts =self ._build_items (snapshot =snapshot ,expenses_input =expenses_input or [],incomes_input =incomes_input or [],assets_input =assets_input or [],debts_input =debts_input or [],)
            if expenses or incomes or assets or debts :
                await uow .financials .replace_draft_items (organization_id =snapshot .organization_id ,subscription_id =snapshot .subscription_id ,client_id =snapshot .client_id ,snapshot_id =snapshot .id ,expenses =expenses ,incomes =incomes ,assets =assets ,debts =debts ,now =now ,)
            await uow .commit ()
            return FinancialSnapshotBundle (snapshot =snapshot ,expenses =tuple (expenses ),incomes =tuple (incomes ),assets =tuple (assets ),debts =tuple (debts ),totals =compute_snapshot_totals (expenses =expenses ,incomes =incomes ,assets =assets ,debts =debts ),)
    async def replace_draft_snapshot (self ,principal :AuthPrincipal ,*,client_id :UUID ,snapshot_id :UUID ,as_of_date :date |None =None ,label :str |None |object =UNSET ,annual_income :Decimal |None |object =UNSET ,risk_tolerance :RiskTolerance |None |object =UNSET ,target_retirement_age :int |None |object =UNSET ,expenses_input :list [tuple [str ,Decimal ,CashFlowFrequency ]],incomes_input :list [tuple [str ,Decimal ,CashFlowFrequency ]],assets_input :list [tuple [str ,Decimal ]],debts_input :list [tuple [str ,Decimal ,Decimal ]],now :datetime ,)->FinancialSnapshotBundle :
        async with self ._uow as uow :
            await self ._require_client (uow ,principal ,client_id ,relation ="can_edit")
            snapshot =await uow .financials .get_snapshot_by_id (principal .organization_id ,principal .subscription_id ,client_id ,snapshot_id ,for_update =True ,)
            if snapshot is None :
                raise FinancialSnapshotNotFoundError ("Financial snapshot not found.")
            snapshot .ensure_editable ()
            if as_of_date is not None :
                snapshot .as_of_date =as_of_date 
            if label is not UNSET :
                snapshot .label =label 
            if annual_income is not UNSET :
                snapshot .annual_income =annual_income 
            if risk_tolerance is not UNSET :
                snapshot .risk_tolerance =risk_tolerance 
            if target_retirement_age is not UNSET :
                snapshot .target_retirement_age =target_retirement_age 
            snapshot .__post_init__ ()
            expenses ,incomes ,assets ,debts =self ._build_items (snapshot =snapshot ,expenses_input =expenses_input ,incomes_input =incomes_input ,assets_input =assets_input ,debts_input =debts_input ,)
            await uow .financials .save_snapshot (snapshot )
            await uow .financials .replace_draft_items (organization_id =snapshot .organization_id ,subscription_id =snapshot .subscription_id ,client_id =snapshot .client_id ,snapshot_id =snapshot .id ,expenses =expenses ,incomes =incomes ,assets =assets ,debts =debts ,now =now ,)
            await uow .commit ()
            return FinancialSnapshotBundle (snapshot =snapshot ,expenses =tuple (expenses ),incomes =tuple (incomes ),assets =tuple (assets ),debts =tuple (debts ),totals =compute_snapshot_totals (expenses =expenses ,incomes =incomes ,assets =assets ,debts =debts ),)
    async def finalize_snapshot (self ,principal :AuthPrincipal ,*,client_id :UUID ,snapshot_id :UUID ,now :datetime ,)->FinancialSnapshotBundle :
        async with self ._uow as uow :
            await self ._require_client (uow ,principal ,client_id ,relation ="can_edit")
            snapshot =await uow .financials .get_snapshot_by_id (principal .organization_id ,principal .subscription_id ,client_id ,snapshot_id ,for_update =True ,)
            if snapshot is None :
                raise FinancialSnapshotNotFoundError ("Financial snapshot not found.")
            snapshot .finalize (now =now )
            await uow .financials .save_snapshot (snapshot )
            if (snapshot .annual_income is not None or snapshot .risk_tolerance is not None or snapshot .target_retirement_age is not None ):
                current_summary =await uow .financials .get_active_summary (principal .organization_id ,principal .subscription_id ,client_id ,for_update =True ,)
                summary =current_summary or ClientFinancialSummary (id =uuid7 (),organization_id =principal .organization_id ,subscription_id =principal .subscription_id ,client_id =client_id ,)
                if snapshot .annual_income is not None :
                    summary .annual_income =snapshot .annual_income 
                if snapshot .risk_tolerance is not None :
                    summary .risk_tolerance =snapshot .risk_tolerance 
                if snapshot .target_retirement_age is not None :
                    summary .target_retirement_age =snapshot .target_retirement_age 
                await uow .financials .upsert_summary (summary )
            bundle =await self ._load_bundle (uow ,snapshot )
            await uow .commit ()
            return bundle 
    async def delete_snapshot (self ,principal :AuthPrincipal ,*,client_id :UUID ,snapshot_id :UUID ,now :datetime ,)->None :
        async with self ._uow as uow :
            await self ._require_client (uow ,principal ,client_id ,relation ="can_delete")
            snapshot =await uow .financials .get_snapshot_by_id (principal .organization_id ,principal .subscription_id ,client_id ,snapshot_id ,for_update =True ,)
            if snapshot is None :
                raise FinancialSnapshotNotFoundError ("Financial snapshot not found.")
            snapshot .soft_delete (now =now )
            await uow .financials .save_snapshot (snapshot )
            await uow .financials .soft_delete_snapshot_items (organization_id =snapshot .organization_id ,subscription_id =snapshot .subscription_id ,client_id =snapshot .client_id ,snapshot_id =snapshot .id ,now =now ,)
            await uow .commit ()
    async def get_actionable_issues (self ,principal :AuthPrincipal ,*,client_id :UUID ,snapshot_id :UUID |None =None ,)->list [dict [str ,Any ]]:
        async with self ._uow as uow :
            await self ._require_client (uow ,principal ,client_id ,relation ="can_view")
            if snapshot_id is not None :
                snapshot =await uow .financials .get_snapshot_by_id (principal .organization_id ,principal .subscription_id ,client_id ,snapshot_id ,)
                if snapshot is None :
                    raise FinancialSnapshotNotFoundError ("Financial snapshot not found.")
            else :
                snapshot =await uow .financials .get_latest_snapshot (principal .organization_id ,principal .subscription_id ,client_id )
                if snapshot is None :
                    return []
            bundle =await self ._load_bundle (uow ,snapshot )
        return calculate_actionable_issues (bundle .to_actionable_snapshot_dict ())
    async def _require_client (self ,uow :AbstractUnitOfWork ,principal :AuthPrincipal ,client_id :UUID ,*,relation :str ,for_update :bool =False ,)->None :
        await uow .set_tenant_context (principal .organization_id ,actor_id =principal .actor_id ,actor_type =principal .actor_type ,)
        client =await uow .clients .get_by_id (principal .organization_id ,principal .subscription_id ,client_id ,for_update =for_update ,)
        await self ._authorizer .require_client_access (actor_membership_id =principal .membership_id ,organization_id =principal .organization_id ,client =client ,relation =relation ,)
    @staticmethod 
    async def _load_bundle (uow :AbstractUnitOfWork ,snapshot :ClientFinancialSnapshot )->FinancialSnapshotBundle :
        expenses ,incomes ,assets ,debts =await uow .financials .get_snapshot_items (snapshot .organization_id ,snapshot .subscription_id ,snapshot .client_id ,snapshot .id ,)
        return FinancialSnapshotBundle (snapshot =snapshot ,expenses =tuple (expenses ),incomes =tuple (incomes ),assets =tuple (assets ),debts =tuple (debts ),totals =compute_snapshot_totals (expenses =expenses ,incomes =incomes ,assets =assets ,debts =debts ),)
    @staticmethod 
    def _build_items (*,snapshot :ClientFinancialSnapshot ,expenses_input :list [tuple [str ,Decimal ,CashFlowFrequency ]],incomes_input :list [tuple [str ,Decimal ,CashFlowFrequency ]],assets_input :list [tuple [str ,Decimal ]],debts_input :list [tuple [str ,Decimal ,Decimal ]],)->tuple [list [ClientExpense ],list [ClientIncome ],list [ClientAsset ],list [ClientDebt ],]:
        expenses =[ClientExpense (id =uuid7 (),organization_id =snapshot .organization_id ,subscription_id =snapshot .subscription_id ,client_id =snapshot .client_id ,snapshot_id =snapshot .id ,description =desc ,amount =amt ,frequency =freq ,)for desc ,amt ,freq in expenses_input ]
        incomes =[ClientIncome (id =uuid7 (),organization_id =snapshot .organization_id ,subscription_id =snapshot .subscription_id ,client_id =snapshot .client_id ,snapshot_id =snapshot .id ,description =desc ,amount =amt ,frequency =freq ,)for desc ,amt ,freq in incomes_input ]
        assets =[ClientAsset (id =uuid7 (),organization_id =snapshot .organization_id ,subscription_id =snapshot .subscription_id ,client_id =snapshot .client_id ,snapshot_id =snapshot .id ,description =desc ,value =val ,)for desc ,val in assets_input ]
        debts =[ClientDebt (id =uuid7 (),organization_id =snapshot .organization_id ,subscription_id =snapshot .subscription_id ,client_id =snapshot .client_id ,snapshot_id =snapshot .id ,description =desc ,balance =bal ,interest_rate =rate ,)for desc ,bal ,rate in debts_input ]
        return expenses ,incomes ,assets ,debts

# === /home/lugia/code/soen490/orbit/backend/app/services/google_meet.py ===
from __future__ import annotations 
import asyncio 
import json 
import uuid 
from dataclasses import dataclass 
from typing import Any 
from uuid import uuid7 
from google .api_core .exceptions import GoogleAPICallError 
from google .apps import meet_v2 
from google .auth .exceptions import RefreshError 
from google .auth .transport .requests import Request as GoogleRequest 
from google .oauth2 .credentials import Credentials 
from google_auth_oauthlib .flow import Flow 
from googleapiclient .discovery import build 
from googleapiclient .errors import HttpError 
from app .core .config import settings 
from app .core .security .token_cipher import InvalidToken ,decrypt_token ,encrypt_token 
from app .dependencies .authentication import AuthPrincipal 
from app .domain .entities import ExternalCalendarConnection 
from app .domain .enums import CalendarConnectionStatus ,CalendarProvider 
from app .domain .exceptions import (ExternalIntegrationError ,IntegrationNotConfiguredError ,IntegrationNotConnectedError ,)
from app .domain .structs import TimeWindow 
from app .domain .uow import AbstractUnitOfWork 
from app .observability .logging_config import get_logger 
logger =get_logger ("app.services.google_meet")
SCOPES =["https://www.googleapis.com/auth/meetings.space.created","https://www.googleapis.com/auth/calendar.app.created",]
ORBIT_CALENDAR_NAME ="Orbit Meetings"
@dataclass (frozen =True ,slots =True )
class GoogleMeetEventResult :
    external_calendar_id :str 
    external_event_id :str 
    meeting_url :str |None 
    meeting_code :str |None 
    calendar_link :str |None 
@dataclass (frozen =True ,slots =True )
class GoogleMeetSpaceResult :
    name :str 
    meeting_uri :str |None 
    meeting_code :str |None 
@dataclass (frozen =True ,slots =True )
class GoogleConnectionStatus :
    connected :bool 
    status :CalendarConnectionStatus |None 
    has_calendar :bool 
class GoogleMeetService :
    def __init__ (self ,uow :AbstractUnitOfWork )->None :
        self ._uow =uow 
    def build_authorization_url (self ,*,redirect_uri :str )->tuple [str ,str ,str ]:
        flow =self ._build_flow (redirect_uri =redirect_uri )
        auth_url ,state =flow .authorization_url (access_type ="offline",prompt ="consent",)
        return auth_url ,state ,flow .code_verifier or ""
    async def complete_oauth_callback (self ,principal :AuthPrincipal ,*,code :str ,state :str ,code_verifier :str ,redirect_uri :str ,)->None :
        flow =self ._build_flow (redirect_uri =redirect_uri ,state =state ,code_verifier =code_verifier ,)
        try :
            await asyncio .to_thread (flow .fetch_token ,code =code )
            credentials =flow .credentials 
            if not isinstance (credentials ,Credentials ):
                raise ExternalIntegrationError ("Google returned an unsupported credential type.")
        except ExternalIntegrationError :
            raise 
        except Exception as exc :
            logger .exception ("Google OAuth token exchange failed")
            raise ExternalIntegrationError ("Google authorization failed.")from exc 
        await self ._save_credentials (principal ,credentials )
    async def get_status (self ,principal :AuthPrincipal )->GoogleConnectionStatus :
        conn =await self ._load_connection (principal )
        if conn is None or conn .status !=CalendarConnectionStatus .ACTIVE :
            return GoogleConnectionStatus (connected =False ,status =conn .status if conn else None ,has_calendar =False ,)
        creds =self ._decrypt_credentials (conn .credentials_ciphertext )
        return GoogleConnectionStatus (connected =creds is not None ,status =conn .status if creds is not None else CalendarConnectionStatus .NEEDS_RECONNECT ,has_calendar =conn .external_calendar_id is not None ,)
    async def disconnect (self ,principal :AuthPrincipal )->None :
        async with self ._uow as uow :
            await uow .set_tenant_context (principal .organization_id ,actor_id =principal .actor_id ,actor_type =principal .actor_type ,)
            await uow .calendar_connections .delete_by_advisor (principal .organization_id ,principal .membership_id ,CalendarProvider .GOOGLE ,)
            await uow .commit ()
    async def create_space (self ,principal :AuthPrincipal )->GoogleMeetSpaceResult :
        creds ,_ =await self ._get_valid_credentials (principal )
        def _call ()->GoogleMeetSpaceResult :
            client =meet_v2 .SpacesServiceClient (credentials =creds )
            space =client .create_space (request =meet_v2 .CreateSpaceRequest ())
            return GoogleMeetSpaceResult (name =space .name ,meeting_uri =space .meeting_uri ,meeting_code =space .meeting_code ,)
        try :
            return await asyncio .to_thread (_call )
        except GoogleAPICallError as exc :
            logger .exception ("Google Meet space creation failed")
            raise ExternalIntegrationError ("Could not create Google Meet space.")from exc 
    async def schedule_calendar_event (self ,principal :AuthPrincipal ,*,title :str ,window :TimeWindow ,attendee_email :str |None =None ,attendee_name :str |None =None ,description :str |None =None ,)->GoogleMeetEventResult :
        creds ,calendar_id =await self ._get_valid_credentials (principal )
        event_body :dict [str ,Any ]={"summary":title ,"start":{"dateTime":window .start_at .isoformat ()},"end":{"dateTime":window .end_at .isoformat ()},"conferenceData":{"createRequest":{"requestId":str (uuid .uuid4 ()),"conferenceSolutionKey":{"type":"hangoutsMeet"},}},}
        if attendee_email :
            attendee :dict [str ,str ]={"email":attendee_email }
            if attendee_name :
                attendee ["displayName"]=attendee_name 
            event_body ["attendees"]=[attendee ]
        if description :
            event_body ["description"]=description 
        def _create_event_sync (existing_calendar_id :str |None ,)->tuple [str ,dict ,bool ]:
            calendar =build ("calendar","v3",credentials =creds ,cache_discovery =False )
            created_new_calendar =False 
            cal_id =existing_calendar_id 
            if cal_id is None :
                cal_id =(calendar .calendars ().insert (body ={"summary":ORBIT_CALENDAR_NAME }).execute ()["id"])
                created_new_calendar =True 
            try :
                event =(calendar .events ().insert (calendarId =cal_id ,body =event_body ,conferenceDataVersion =1 ,sendUpdates ="all",).execute ())
            except HttpError as err :
                if err .resp .status !=404 :
                    raise 
                cal_id =(calendar .calendars ().insert (body ={"summary":ORBIT_CALENDAR_NAME }).execute ()["id"])
                created_new_calendar =True 
                event =(calendar .events ().insert (calendarId =cal_id ,body =event_body ,conferenceDataVersion =1 ,sendUpdates ="all",).execute ())
            return cal_id ,event ,created_new_calendar 
        try :
            cal_id ,event ,created_new_cal =await asyncio .to_thread (_create_event_sync ,calendar_id )
        except HttpError as exc :
            logger .exception ("Google Calendar meeting creation failed")
            raise ExternalIntegrationError ("Could not create Google Meet meeting.")from exc 
        if created_new_cal :
            async with self ._uow as uow :
                await uow .set_tenant_context (principal .organization_id ,actor_id =principal .actor_id ,actor_type =principal .actor_type ,)
                await uow .calendar_connections .update_calendar_id (principal .organization_id ,principal .membership_id ,CalendarProvider .GOOGLE ,cal_id ,)
                await uow .commit ()
        return GoogleMeetEventResult (external_calendar_id =cal_id ,external_event_id =str (event ["id"]),meeting_url =event .get ("hangoutLink"),meeting_code =event .get ("conferenceData",{}).get ("conferenceId"),calendar_link =event .get ("htmlLink"),)
    async def update_calendar_event (self ,principal :AuthPrincipal ,*,external_calendar_id :str ,external_event_id :str ,window :TimeWindow ,)->None :
        creds ,_ =await self ._get_valid_credentials (principal )
        def _patch_sync ()->None :
            calendar =build ("calendar","v3",credentials =creds ,cache_discovery =False )
            calendar .events ().patch (calendarId =external_calendar_id ,eventId =external_event_id ,body ={"start":{"dateTime":window .start_at .isoformat ()},"end":{"dateTime":window .end_at .isoformat ()},},sendUpdates ="all",).execute ()
        try :
            await asyncio .to_thread (_patch_sync )
        except HttpError as exc :
            if exc .resp .status in (404 ,410 ):
                logger .warning ("Google Calendar event %s already removed",external_event_id )
                return 
            logger .exception ("Google Calendar event update failed")
            raise ExternalIntegrationError ("Could not update Google Calendar event.")from exc 
    async def delete_calendar_event (self ,principal :AuthPrincipal ,*,external_calendar_id :str ,external_event_id :str ,)->None :
        creds ,_ =await self ._get_valid_credentials (principal )
        def _delete_sync ()->None :
            calendar =build ("calendar","v3",credentials =creds ,cache_discovery =False )
            calendar .events ().delete (calendarId =external_calendar_id ,eventId =external_event_id ,sendUpdates ="all",).execute ()
        try :
            await asyncio .to_thread (_delete_sync )
        except HttpError as exc :
            if exc .resp .status in (404 ,410 ):
                return 
            logger .exception ("Google Calendar event deletion failed")
            raise ExternalIntegrationError ("Could not delete Google Calendar event.")from exc 
    async def _mark_needs_reconnect (self ,principal :AuthPrincipal )->None :
        async with self ._uow as uow :
            await uow .set_tenant_context (principal .organization_id ,actor_id =principal .actor_id ,actor_type =principal .actor_type ,)
            await uow .calendar_connections .update_status (principal .organization_id ,principal .membership_id ,CalendarProvider .GOOGLE ,CalendarConnectionStatus .NEEDS_RECONNECT ,)
            await uow .commit ()
    async def _load_connection (self ,principal :AuthPrincipal )->ExternalCalendarConnection |None :
        async with self ._uow as uow :
            await uow .set_tenant_context (principal .organization_id ,actor_id =principal .actor_id ,actor_type =principal .actor_type ,)
            return await uow .calendar_connections .get_by_advisor (principal .organization_id ,principal .membership_id ,CalendarProvider .GOOGLE ,)
    async def _save_credentials (self ,principal :AuthPrincipal ,creds :Credentials )->None :
        conn =ExternalCalendarConnection (id =uuid7 (),organization_id =principal .organization_id ,advisor_membership_id =principal .membership_id ,provider =CalendarProvider .GOOGLE ,credentials_ciphertext =encrypt_token (creds .to_json ()),status =CalendarConnectionStatus .ACTIVE ,)
        async with self ._uow as uow :
            await uow .set_tenant_context (principal .organization_id ,actor_id =principal .actor_id ,actor_type =principal .actor_type ,)
            await uow .calendar_connections .upsert (conn )
            await uow .commit ()
    async def _get_valid_credentials (self ,principal :AuthPrincipal )->tuple [Credentials ,str |None ]:
        conn =await self ._load_connection (principal )
        if conn is None :
            raise IntegrationNotConnectedError ("Google account not connected.")
        if conn .status !=CalendarConnectionStatus .ACTIVE :
            raise IntegrationNotConnectedError ("Google account must be reconnected.")
        creds =self ._decrypt_credentials (conn .credentials_ciphertext )
        if creds is None :
            await self ._mark_needs_reconnect (principal )
            raise IntegrationNotConnectedError ("Google account must be reconnected.")
        if not creds .valid :
            try :
                await asyncio .to_thread (creds .refresh ,GoogleRequest ())
            except RefreshError as exc :
                await self ._mark_needs_reconnect (principal )
                raise IntegrationNotConnectedError ("Google account must be reconnected.")from exc 
            await self ._save_credentials (principal ,creds )
        return creds ,conn .external_calendar_id 
    @staticmethod 
    def _decrypt_credentials (ciphertext :str )->Credentials |None :
        try :
            info =json .loads (decrypt_token (ciphertext ))
        except InvalidToken :
            logger .warning ("Stored Google credentials could not be decrypted")
            return None 
        return Credentials .from_authorized_user_info (info ,SCOPES )
    @staticmethod 
    def _build_flow (*,redirect_uri :str ,state :str |None =None ,code_verifier :str |None =None ,)->Flow :
        try :
            flow =Flow .from_client_secrets_file (settings .GOOGLE_CLIENT_SECRETS_FILE ,scopes =SCOPES ,state =state ,code_verifier =code_verifier or None ,autogenerate_code_verifier =code_verifier is None ,)
        except FileNotFoundError as exc :
            raise IntegrationNotConfiguredError ("Google integration is not configured.")from exc 
        flow .redirect_uri =redirect_uri 
        return flow

# === /home/lugia/code/soen490/orbit/backend/app/services/meetings.py ===
from __future__ import annotations 
from datetime import UTC ,datetime 
from uuid import UUID ,uuid7 
from app .dependencies .authentication import AuthPrincipal 
from app .domain .authorization import AbstractAuthorizer ,PrimaryAdvisorAuthorizer 
from app .domain .entities import AuthzTupleSpec ,Meeting ,Note 
from app .domain .enums import MeetingCompletionStatus ,MeetingMode 
from app .domain .exceptions import (ExternalIntegrationError ,IntegrationNotConfiguredError ,IntegrationNotConnectedError ,ValidationDomainError ,)
from app .domain .structs import MeetingListItem ,TimeWindow 
from app .domain .uow import AbstractUnitOfWork 
from app .observability .logging_config import get_logger 
from app .services .google_meet import GoogleMeetService 
_GOOGLE_SYNC_ERRORS =(ExternalIntegrationError ,IntegrationNotConnectedError ,IntegrationNotConfiguredError ,OSError ,)
logger =get_logger ("app.services.meetings")
class MeetingService :
    def __init__ (self ,uow :AbstractUnitOfWork ,authorizer :AbstractAuthorizer |None =None ,google_meet :GoogleMeetService |None =None ,)->None :
        self ._uow =uow 
        self ._authorizer =authorizer or PrimaryAdvisorAuthorizer ()
        self ._google_meet =google_meet 
    async def list_meetings (self ,principal :AuthPrincipal ,*,client_id :UUID |None =None ,completion_status :MeetingCompletionStatus |None =None ,limit :int =50 ,offset :int =0 ,)->list [MeetingListItem ]:
        async with self ._uow as uow :
            await uow .set_tenant_context (principal .organization_id ,actor_id =principal .actor_id ,actor_type =principal .actor_type ,)
            if client_id is not None :
                client =await uow .clients .get_by_id (principal .organization_id ,principal .subscription_id ,client_id ,advisor_membership_id =principal .membership_id ,)
                await self ._authorizer .require_client_access (actor_membership_id =principal .membership_id ,organization_id =principal .organization_id ,client =client ,relation ="can_view",)
            return await uow .meetings .list_for_advisor (principal .organization_id ,principal .subscription_id ,principal .membership_id ,client_id =client_id ,completion_status =completion_status ,limit =limit ,offset =offset ,)
    async def get_meeting (self ,principal :AuthPrincipal ,*,meeting_id :UUID )->Meeting :
        async with self ._uow as uow :
            await uow .set_tenant_context (principal .organization_id ,actor_id =principal .actor_id ,actor_type =principal .actor_type ,)
            meeting =await uow .meetings .get_by_id (principal .organization_id ,principal .subscription_id ,meeting_id )
            return await self ._authorizer .require_meeting_access (actor_membership_id =principal .membership_id ,organization_id =principal .organization_id ,meeting =meeting ,relation ="can_view",)
    async def get_briefing_notes (self ,principal :AuthPrincipal ,*,meeting_id :UUID )->list [Note ]:
        async with self ._uow as uow :
            await uow .set_tenant_context (principal .organization_id ,actor_id =principal .actor_id ,actor_type =principal .actor_type ,)
            fetched =await uow .meetings .get_by_id (principal .organization_id ,principal .subscription_id ,meeting_id ,advisor_membership_id =principal .membership_id ,)
            meeting =await self ._authorizer .require_meeting_access (actor_membership_id =principal .membership_id ,organization_id =principal .organization_id ,meeting =fetched ,relation ="can_view",)
            if meeting .client_id is None :
                return []
            return await uow .notes .list_by_client (principal .organization_id ,principal .subscription_id ,meeting .client_id ,advisor_membership_id =principal .membership_id ,)
    async def create_meeting (self ,principal :AuthPrincipal ,*,title :str ,scheduled_window :TimeWindow ,client_id :UUID |None =None ,meeting_mode :MeetingMode =MeetingMode .VIDEO ,category :str |None =None ,agenda :str |None =None ,location_or_platform :str |None =None ,is_busy :bool =True ,create_google_meet :bool =False ,)->Meeting :
        client_email :str |None =None 
        client_name :str |None =None 
        if client_id is not None :
            async with self ._uow as uow :
                await uow .set_tenant_context (principal .organization_id ,actor_id =principal .actor_id ,actor_type =principal .actor_type ,)
                fetched_client =await uow .clients .get_by_id (principal .organization_id ,principal .subscription_id ,client_id )
                client =await self ._authorizer .require_client_access (actor_membership_id =principal .membership_id ,organization_id =principal .organization_id ,client =fetched_client ,relation ="can_create",)
                client_email =client .email 
                client_name =client .display_name 
        meeting_url :str |None =None 
        meeting_code :str |None =None 
        ext_cal_id :str |None =None 
        ext_event_id :str |None =None 
        if create_google_meet :
            if self ._google_meet is None :
                raise ValidationDomainError ("Google Meet service is unavailable.")
            event =await self ._google_meet .schedule_calendar_event (principal ,title =title ,window =scheduled_window ,attendee_email =client_email ,attendee_name =client_name ,description =agenda ,)
            meeting_url =event .meeting_url 
            meeting_code =event .meeting_code 
            ext_cal_id =event .external_calendar_id 
            ext_event_id =event .external_event_id 
            location_or_platform =location_or_platform or "Google Meet"
        meeting =Meeting (id =uuid7 (),organization_id =principal .organization_id ,subscription_id =principal .subscription_id ,advisor_membership_id =principal .membership_id ,organizer_membership_id =principal .membership_id ,client_id =client_id ,title =title ,category =category ,agenda =agenda ,meeting_mode =meeting_mode ,location_or_platform =location_or_platform ,meeting_url =meeting_url ,meeting_code =meeting_code ,external_calendar_id =ext_cal_id ,external_event_id =ext_event_id ,is_busy =is_busy ,scheduled_window =scheduled_window ,completion_status =MeetingCompletionStatus .SCHEDULED ,)
        try :
            async with self ._uow as uow :
                await uow .set_tenant_context (principal .organization_id ,actor_id =principal .actor_id ,actor_type =principal .actor_type ,)
                await uow .meetings .add (meeting )
                await uow .outbox .enqueue_tuple_upserts (organization_id =principal .organization_id ,aggregate_type ="meeting",aggregate_id =meeting .id ,tuples =self ._meeting_tuples (meeting ),)
                await uow .commit ()
                return meeting 
        except Exception :
            if self ._google_meet is not None and ext_cal_id and ext_event_id :
                try :
                    await self ._google_meet .delete_calendar_event (principal ,external_calendar_id =ext_cal_id ,external_event_id =ext_event_id ,)
                except _GOOGLE_SYNC_ERRORS :
                    logger .warning ("Failed to clean up orphaned Google Calendar event %s after DB error",ext_event_id ,)
            raise 
    async def reschedule_meeting (self ,principal :AuthPrincipal ,*,meeting_id :UUID ,new_window :TimeWindow ,now :datetime ,)->Meeting :
        async with self ._uow as uow :
            await uow .set_tenant_context (principal .organization_id ,actor_id =principal .actor_id ,actor_type =principal .actor_type ,)
            fetched =await uow .meetings .get_by_id (principal .organization_id ,principal .subscription_id ,meeting_id ,for_update =True ,)
            meeting =await self ._authorizer .require_meeting_access (actor_membership_id =principal .membership_id ,organization_id =principal .organization_id ,meeting =fetched ,relation ="can_edit",)
            meeting .reschedule (new_window =new_window ,now =now )
            await uow .meetings .save (meeting )
            await uow .bookings .sync_from_internal_meeting_reschedule (organization_id =principal .organization_id ,subscription_id =principal .subscription_id ,internal_meeting_id =meeting .id ,new_slot =new_window ,)
            await uow .commit ()
        if (self ._google_meet is not None and meeting .external_calendar_id and meeting .external_event_id ):
            try :
                await self ._google_meet .update_calendar_event (principal ,external_calendar_id =meeting .external_calendar_id ,external_event_id =meeting .external_event_id ,window =new_window ,)
            except _GOOGLE_SYNC_ERRORS :
                logger .warning ("Failed to sync rescheduled Google event %s",meeting .external_event_id ,)
        return meeting 
    async def update_completion_status (self ,principal :AuthPrincipal ,*,meeting_id :UUID ,completion_status :MeetingCompletionStatus ,now :datetime |None =None ,)->Meeting :
        effective_now =now or datetime .now (UTC )
        async with self ._uow as uow :
            await uow .set_tenant_context (principal .organization_id ,actor_id =principal .actor_id ,actor_type =principal .actor_type ,)
            fetched =await uow .meetings .get_by_id (principal .organization_id ,principal .subscription_id ,meeting_id ,for_update =True ,)
            meeting =await self ._authorizer .require_meeting_access (actor_membership_id =principal .membership_id ,organization_id =principal .organization_id ,meeting =fetched ,relation ="can_edit",)
            if completion_status ==MeetingCompletionStatus .CANCELLED :
                meeting .cancel ()
            else :
                meeting .completion_status =completion_status 
            meeting .__post_init__ ()
            await uow .meetings .save (meeting )
            if completion_status ==MeetingCompletionStatus .CANCELLED :
                await uow .bookings .cancel_by_internal_meeting (organization_id =principal .organization_id ,subscription_id =principal .subscription_id ,internal_meeting_id =meeting .id ,now =effective_now ,)
            await uow .commit ()
        if (completion_status ==MeetingCompletionStatus .CANCELLED and self ._google_meet is not None and meeting .external_calendar_id and meeting .external_event_id ):
            try :
                await self ._google_meet .delete_calendar_event (principal ,external_calendar_id =meeting .external_calendar_id ,external_event_id =meeting .external_event_id ,)
            except _GOOGLE_SYNC_ERRORS :
                logger .warning ("Failed to delete cancelled Google event %s",meeting .external_event_id ,)
        return meeting 
    async def delete_meeting (self ,principal :AuthPrincipal ,*,meeting_id :UUID ,now :datetime )->None :
        async with self ._uow as uow :
            await uow .set_tenant_context (principal .organization_id ,actor_id =principal .actor_id ,actor_type =principal .actor_type ,)
            fetched =await uow .meetings .get_by_id (principal .organization_id ,principal .subscription_id ,meeting_id ,for_update =True ,)
            meeting =await self ._authorizer .require_meeting_access (actor_membership_id =principal .membership_id ,organization_id =principal .organization_id ,meeting =fetched ,relation ="can_delete",)
            meeting .soft_delete (now =now )
            await uow .meetings .save (meeting )
            await uow .bookings .cancel_by_internal_meeting (organization_id =principal .organization_id ,subscription_id =principal .subscription_id ,internal_meeting_id =meeting .id ,now =now ,reason ="Meeting deleted by advisor",)
            await uow .outbox .enqueue_tuple_revocations (organization_id =principal .organization_id ,aggregate_type ="meeting",aggregate_id =meeting .id ,tuples =self ._meeting_tuples (meeting ),)
            await uow .commit ()
        if (self ._google_meet is not None and meeting .external_calendar_id and meeting .external_event_id ):
            try :
                await self ._google_meet .delete_calendar_event (principal ,external_calendar_id =meeting .external_calendar_id ,external_event_id =meeting .external_event_id ,)
            except _GOOGLE_SYNC_ERRORS :
                logger .warning ("Failed to delete Google event %s for deleted meeting",meeting .external_event_id ,)
    @staticmethod 
    def _meeting_tuples (meeting :Meeting )->list [AuthzTupleSpec ]:
        tuples =[AuthzTupleSpec (user_key =f"subscription:{meeting .subscription_id }",relation ="subscription",object_key =f"meeting:{meeting .id }",)]
        if meeting .client_id is not None :
            tuples .append (AuthzTupleSpec (user_key =f"client:{meeting .client_id }",relation ="client",object_key =f"meeting:{meeting .id }",))
        if meeting .advisor_membership_id is not None :
            tuples .append (AuthzTupleSpec (user_key =f"membership:{meeting .advisor_membership_id }",relation ="advisor",object_key =f"meeting:{meeting .id }",))
        if meeting .organizer_membership_id is not None :
            tuples .append (AuthzTupleSpec (user_key =f"membership:{meeting .organizer_membership_id }",relation ="organizer_membership",object_key =f"meeting:{meeting .id }",))
        return tuples

# === /home/lugia/code/soen490/orbit/backend/app/services/notes.py ===
from __future__ import annotations 
from datetime import UTC ,datetime 
from uuid import UUID ,uuid7 
from app .dependencies .authentication import AuthPrincipal 
from app .domain .authorization import AbstractAuthorizer ,PrimaryAdvisorAuthorizer 
from app .domain .entities import AuthzTupleSpec ,Note 
from app .domain .uow import AbstractUnitOfWork 
class NoteService :
    def __init__ (self ,uow :AbstractUnitOfWork ,authorizer :AbstractAuthorizer |None =None ,)->None :
        self ._uow =uow 
        self ._authorizer =authorizer or PrimaryAdvisorAuthorizer ()
    async def list_client_notes (self ,principal :AuthPrincipal ,*,client_id :UUID ,limit :int =50 ,offset :int =0 ,)->list [Note ]:
        async with self ._uow as uow :
            await uow .set_tenant_context (principal .organization_id ,actor_id =principal .actor_id ,actor_type =principal .actor_type ,)
            client =await uow .clients .get_by_id (principal .organization_id ,principal .subscription_id ,client_id ,advisor_membership_id =principal .membership_id ,)
            await self ._authorizer .require_client_access (actor_membership_id =principal .membership_id ,organization_id =principal .organization_id ,client =client ,relation ="can_view",)
            return await uow .notes .list_by_client (principal .organization_id ,principal .subscription_id ,client_id ,advisor_membership_id =principal .membership_id ,limit =limit ,offset =offset ,)
    async def get_note (self ,principal :AuthPrincipal ,*,note_id :UUID )->Note :
        async with self ._uow as uow :
            await uow .set_tenant_context (principal .organization_id ,actor_id =principal .actor_id ,actor_type =principal .actor_type ,)
            found =await uow .notes .get_by_id (principal .organization_id ,principal .subscription_id ,note_id ,)
            note ,client_advisor_id =found if found is not None else (None ,None )
            return await self ._authorizer .require_note_access (actor_membership_id =principal .membership_id ,organization_id =principal .organization_id ,note =note ,client_advisor_membership_id =client_advisor_id ,relation ="can_view",)
    async def create_note (self ,principal :AuthPrincipal ,*,client_id :UUID ,title :str ,content :str ,)->Note :
        async with self ._uow as uow :
            await uow .set_tenant_context (principal .organization_id ,actor_id =principal .actor_id ,actor_type =principal .actor_type ,)
            client =await uow .clients .get_by_id (principal .organization_id ,principal .subscription_id ,client_id ,advisor_membership_id =principal .membership_id ,)
            await self ._authorizer .require_client_access (actor_membership_id =principal .membership_id ,organization_id =principal .organization_id ,client =client ,relation ="can_create",)
            note =Note (id =uuid7 (),organization_id =principal .organization_id ,subscription_id =principal .subscription_id ,client_id =client_id ,title =title ,content =content ,author_membership_id =principal .membership_id ,)
            await uow .notes .add (note )
            await uow .outbox .enqueue_tuple_upserts (organization_id =principal .organization_id ,aggregate_type ="note",aggregate_id =note .id ,tuples =self ._note_tuples (note ),)
            await uow .commit ()
            return note 
    async def update_note (self ,principal :AuthPrincipal ,*,note_id :UUID ,title :str |None =None ,content :str |None =None ,now :datetime |None =None ,)->Note :
        effective_now =now or datetime .now (UTC )
        async with self ._uow as uow :
            await uow .set_tenant_context (principal .organization_id ,actor_id =principal .actor_id ,actor_type =principal .actor_type ,)
            found =await uow .notes .get_by_id (principal .organization_id ,principal .subscription_id ,note_id ,for_update =True ,)
            fetched ,client_advisor_id =found if found is not None else (None ,None )
            note =await self ._authorizer .require_note_access (actor_membership_id =principal .membership_id ,organization_id =principal .organization_id ,note =fetched ,client_advisor_membership_id =client_advisor_id ,relation ="can_edit",)
            prev_version =note .version 
            prev_title =note .title 
            prev_content =note .content 
            prev_updated_at =note .updated_at or note .created_at or effective_now 
            if title is not None :
                note .title =title 
            if content is not None :
                note .content =content 
            note .__post_init__ ()
            if note .title !=prev_title or note .content !=prev_content :
                await uow .notes .archive_version (organization_id =note .organization_id ,subscription_id =note .subscription_id ,note_id =note .id ,version_number =prev_version ,title =prev_title ,content =prev_content ,edited_by_membership_id =principal .membership_id ,edited_by_agent_id =None ,version_updated_at =prev_updated_at ,)
                note .version =prev_version +1 
                await uow .notes .save (note )
                await uow .commit ()
            return note 
    async def delete_note (self ,principal :AuthPrincipal ,*,note_id :UUID ,now :datetime ,)->None :
        async with self ._uow as uow :
            await uow .set_tenant_context (principal .organization_id ,actor_id =principal .actor_id ,actor_type =principal .actor_type ,)
            found =await uow .notes .get_by_id (principal .organization_id ,principal .subscription_id ,note_id ,for_update =True ,)
            fetched ,client_advisor_id =found if found is not None else (None ,None )
            note =await self ._authorizer .require_note_access (actor_membership_id =principal .membership_id ,organization_id =principal .organization_id ,note =fetched ,client_advisor_membership_id =client_advisor_id ,relation ="can_delete",)
            note .soft_delete (now =now )
            await uow .notes .save (note )
            await uow .outbox .enqueue_tuple_revocations (organization_id =principal .organization_id ,aggregate_type ="note",aggregate_id =note .id ,tuples =self ._note_tuples (note ),)
            await uow .commit ()
    @staticmethod 
    def _note_tuples (note :Note )->list [AuthzTupleSpec ]:
        tuples =[AuthzTupleSpec (user_key =f"client:{note .client_id }",relation ="client",object_key =f"note:{note .id }",)]
        if note .author_membership_id is not None :
            tuples .append (AuthzTupleSpec (user_key =f"membership:{note .author_membership_id }",relation ="author_membership",object_key =f"note:{note .id }",))
        return tuples

# === /home/lugia/code/soen490/orbit/backend/app/services/priority_actions.py ===
"""Ranking rules for the advisor dashboard's priority actions.

The criteria are documented in docs/priority-actions.md. Keep the two in sync.
"""
from __future__ import annotations 
from dataclasses import dataclass 
from datetime import date 
from uuid import UUID 
from zoneinfo import ZoneInfo 
from app .domain .enums import OnboardingStage ,TaskPriority ,TaskStatus 
from app .domain .structs import PriorityActionCandidate 
ACTIVE_STATUSES :tuple [TaskStatus ,...]=(TaskStatus .TODO ,TaskStatus .IN_PROGRESS ,TaskStatus .IN_REVIEW ,)
DUE_SOON_DAYS =2 
HIGH_PRIORITY_WINDOW_DAYS =7 
URGENCY_ORDER ={"overdue":0 ,"due_soon":1 ,"high_priority":2 }
PRIORITY_ORDER ={TaskPriority .HIGH :0 ,TaskPriority .MEDIUM :1 ,TaskPriority .LOW :2 ,}
@dataclass (frozen =True ,slots =True )
class RankedPriorityAction :
    task_id :UUID 
    client_id :UUID 
    client_name :str 
    title :str 
    onboarding_stage :OnboardingStage |None 
    due_date :date 
    priority :TaskPriority 
    task_status :TaskStatus 
    urgency :str 
    days_until_due :int 
    urgency_reason :str 
def classify_urgency (status :TaskStatus ,priority :TaskPriority ,due_date :date ,today :date ,)->str |None :
    if status not in ACTIVE_STATUSES :
        return None 
    days_until_due =(due_date -today ).days 
    if days_until_due <0 :
        return "overdue"
    if days_until_due <=DUE_SOON_DAYS :
        return "due_soon"
    if priority ==TaskPriority .HIGH and days_until_due <=HIGH_PRIORITY_WINDOW_DAYS :
        return "high_priority"
    return None 
def describe_urgency (urgency :str ,days_until_due :int )->str :
    if urgency =="overdue":
        days =-days_until_due 
        return f"Overdue by {days } day{'s'if days !=1 else ''}"
    if days_until_due ==0 :
        return "Due today"
    if days_until_due ==1 :
        return "Due tomorrow"
    if urgency =="due_soon":
        return f"Due in {days_until_due } days"
    return f"High priority, due in {days_until_due } days"
def rank_priority_actions (candidates :list [PriorityActionCandidate ],*,today :date ,tz :ZoneInfo ,)->list [RankedPriorityAction ]:
    actions :list [RankedPriorityAction ]=[]
    for item in candidates :
        local_due =item .due_at .astimezone (tz ).date ()
        urgency =classify_urgency (item .task_status ,item .priority ,local_due ,today )
        if urgency is None :
            continue 
        days_until_due =(local_due -today ).days 
        actions .append (RankedPriorityAction (task_id =item .task_id ,client_id =item .client_id ,client_name =item .client_name ,title =item .title ,onboarding_stage =item .onboarding_stage ,due_date =local_due ,priority =item .priority ,task_status =item .task_status ,urgency =urgency ,days_until_due =days_until_due ,urgency_reason =describe_urgency (urgency ,days_until_due ),))
    actions .sort (key =lambda a :(URGENCY_ORDER [a .urgency ],PRIORITY_ORDER .get (a .priority ,len (PRIORITY_ORDER )),a .due_date ,str (a .task_id ),))
    return actions

# === /home/lugia/code/soen490/orbit/backend/app/services/protection_needs.py ===
from __future__ import annotations 
from datetime import datetime 
from decimal import Decimal 
from uuid import UUID ,uuid7 
from app .dependencies .authentication import AuthPrincipal 
from app .domain .authorization import AbstractAuthorizer ,PrimaryAdvisorAuthorizer 
from app .domain .entities import ClientProtectionNeed 
from app .domain .enums import ProtectionNeedType 
from app .domain .exceptions import ProtectionNeedNotFoundError 
from app .domain .uow import AbstractUnitOfWork 
class ProtectionNeedService :
    def __init__ (self ,uow :AbstractUnitOfWork ,authorizer :AbstractAuthorizer |None =None ,)->None :
        self ._uow =uow 
        self ._authorizer =authorizer or PrimaryAdvisorAuthorizer ()
    async def list_for_client (self ,principal :AuthPrincipal ,*,client_id :UUID ,)->list [ClientProtectionNeed ]:
        async with self ._uow as uow :
            await uow .set_tenant_context (principal .organization_id ,actor_id =principal .actor_id ,actor_type =principal .actor_type ,)
            client =await uow .clients .get_by_id (principal .organization_id ,principal .subscription_id ,client_id )
            await self ._authorizer .require_client_access (actor_membership_id =principal .membership_id ,organization_id =principal .organization_id ,client =client ,relation ="can_view",)
            return await uow .protection_needs .list_by_client (principal .organization_id ,principal .subscription_id ,client_id )
    async def create_many (self ,principal :AuthPrincipal ,*,client_id :UUID ,items :list [tuple [ProtectionNeedType ,Decimal ,bool ]],)->list [ClientProtectionNeed ]:
        async with self ._uow as uow :
            await uow .set_tenant_context (principal .organization_id ,actor_id =principal .actor_id ,actor_type =principal .actor_type ,)
            client =await uow .clients .get_by_id (principal .organization_id ,principal .subscription_id ,client_id ,for_update =True ,)
            await self ._authorizer .require_client_access (actor_membership_id =principal .membership_id ,organization_id =principal .organization_id ,client =client ,relation ="can_edit",)
            needs =[ClientProtectionNeed (id =uuid7 (),organization_id =principal .organization_id ,subscription_id =principal .subscription_id ,client_id =client_id ,need_type =need_type ,amount =amount ,is_secured =is_secured ,)for need_type ,amount ,is_secured in items ]
            await uow .protection_needs .add_many (needs )
            await uow .commit ()
            return needs 
    async def update_need (self ,principal :AuthPrincipal ,*,client_id :UUID ,need_id :UUID ,need_type :ProtectionNeedType |None =None ,amount :Decimal |None =None ,is_secured :bool |None =None ,)->ClientProtectionNeed :
        async with self ._uow as uow :
            await uow .set_tenant_context (principal .organization_id ,actor_id =principal .actor_id ,actor_type =principal .actor_type ,)
            client =await uow .clients .get_by_id (principal .organization_id ,principal .subscription_id ,client_id )
            await self ._authorizer .require_client_access (actor_membership_id =principal .membership_id ,organization_id =principal .organization_id ,client =client ,relation ="can_edit",)
            need =await uow .protection_needs .get_by_id (principal .organization_id ,principal .subscription_id ,client_id ,need_id ,for_update =True ,)
            if need is None :
                raise ProtectionNeedNotFoundError ("Protection need not found.")
            if need_type is not None :
                need .need_type =need_type 
            if amount is not None :
                need .amount =amount 
            if is_secured is not None :
                need .is_secured =is_secured 
            need .__post_init__ ()
            await uow .protection_needs .save (need )
            await uow .commit ()
            return need 
    async def delete_need (self ,principal :AuthPrincipal ,*,client_id :UUID ,need_id :UUID ,now :datetime ,)->None :
        async with self ._uow as uow :
            await uow .set_tenant_context (principal .organization_id ,actor_id =principal .actor_id ,actor_type =principal .actor_type ,)
            client =await uow .clients .get_by_id (principal .organization_id ,principal .subscription_id ,client_id )
            await self ._authorizer .require_client_access (actor_membership_id =principal .membership_id ,organization_id =principal .organization_id ,client =client ,relation ="can_delete",)
            need =await uow .protection_needs .get_by_id (principal .organization_id ,principal .subscription_id ,client_id ,need_id ,for_update =True ,)
            if need is None :
                raise ProtectionNeedNotFoundError ("Protection need not found.")
            need .soft_delete (now =now )
            await uow .protection_needs .save (need )
            await uow .commit ()

# === /home/lugia/code/soen490/orbit/backend/app/services/public_booking.py ===
from __future__ import annotations 
import asyncio 
import calendar 
import hashlib 
import secrets 
from collections .abc import Callable 
from dataclasses import dataclass 
from datetime import UTC ,date ,datetime ,time ,timedelta 
from urllib .parse import quote 
from uuid import UUID 
from app .core .config import settings 
from app .domain .entities import AuthzTupleSpec ,Booking ,MeetingType ,PublicBookingLink 
from app .domain .enums import BookingStatus 
from app .domain .exceptions import (BookingLinkInvalidError ,HoldExpiredError ,InvalidCancellationTokenError ,InvalidSlotSelectionError ,)
from app .domain .structs import BookableSlot ,DailyAvailabilitySummary ,TimeWindow 
from app .domain .uow import AbstractUnitOfWork 
from app .services import booking_emails 
from app .services .availability import AvailabilityDomainService 
@dataclass (frozen =True ,slots =True )
class WeeklyAvailabilityResult :
    advisor_display_name :str 
    meeting_type :MeetingType 
    slots :list [BookableSlot ]
@dataclass (frozen =True ,slots =True )
class MonthlyAvailabilityResult :
    advisor_display_name :str 
    meeting_type :MeetingType 
    days :list [DailyAvailabilitySummary ]
@dataclass (frozen =True ,slots =True )
class ConfirmedBookingResult :
    booking :Booking 
    cancel_token :str 
    @property 
    def booking_id (self )->UUID :
        return self .booking .id 
    @property 
    def status (self )->BookingStatus :
        return self .booking .status 
    @property 
    def start_at (self )->datetime :
        return self .booking .slot_window .start_at 
    @property 
    def end_at (self )->datetime :
        return self .booking .slot_window .end_at 
    @property 
    def prospect_timezone (self )->str :
        return self .booking .prospect_timezone 
    @property 
    def meeting_topic (self )->str |None :
        return self .booking .meeting_topic 
    @property 
    def cancelled_at (self )->datetime |None :
        return self .booking .cancelled_at 
def hash_cancel_token (raw_token :str )->str :
    return hashlib .sha256 (raw_token .strip ().encode ("utf-8")).hexdigest ()
def _build_manage_url (public_token :str ,raw_cancel_token :str )->str :
    base =settings .FRONTEND_URL .rstrip ("/")
    token_path =quote (public_token ,safe ="")
    cancel_fragment =quote (raw_cancel_token ,safe ="")
    return (f"{base }/book-meeting/{token_path }?action=manage#cancel_token={cancel_fragment }")
async def _dispatch_emails (tasks :list [Callable [[],None ]])->None :
    for fn in tasks :
        await asyncio .to_thread (fn )
class PublicBookingService :
    """
    Coordinates the public booking workflows across Domain Entities,
    AvailabilityDomainService, and the Unit of Work.
    """
    def __init__ (self ,uow :AbstractUnitOfWork )->None :
        self ._uow =uow 
    async def _resolve_link_and_lock_tenant (self ,uow :AbstractUnitOfWork ,public_token :str ,now :datetime ,)->tuple [PublicBookingLink ,MeetingType ,str ]:
        """
        Public requests arrive with only a public_token string, not an organization_id.
        1. temporarily enable bypass_rls=True to look up public_token.
        2. once found, lock pgsql RLS to link.organization_id with bypass_rls=False so all subsequent queries/writes
           in this transaction are fenced to that single tenant.
        """
        await uow .set_tenant_context (None ,bypass_rls =True )
        resolved =await uow .schedules .get_active_booking_link (public_token ,now )
        if resolved is None :
            raise BookingLinkInvalidError ("Booking link is invalid, inactive, or expired.")
        link ,meeting_type ,advisor_name =resolved 
        link .validate_usable (now )
        await uow .set_tenant_context (link .organization_id ,bypass_rls =False )
        return link ,meeting_type ,advisor_name 
    async def get_weekly_availability (self ,*,public_token :str ,start_date :date ,end_date :date ,now :datetime ,)->WeeklyAvailabilityResult :
        """
        Fetches bookable slots for 1-14 day window.
        Strips all internal meeting PII by querying only opaque busy TimeWindows.
        """
        if end_date <start_date or (end_date -start_date ).days >14 :
            raise InvalidSlotSelectionError ("Weekly availability range must be between 1 and 14 days.")
        async with self ._uow as uow :
            link ,meeting_type ,advisor_name =await self ._resolve_link_and_lock_tenant (uow ,public_token ,now )
            padded_start =start_date -timedelta (days =1 )
            padded_end =end_date +timedelta (days =1 )
            search_window =TimeWindow (datetime .combine (padded_start ,time .min ,tzinfo =UTC ),datetime .combine (padded_end ,time .max ,tzinfo =UTC ),)
            rules =await uow .schedules .get_advisor_rules (link .organization_id ,meeting_type .advisor_membership_id )
            overrides =await uow .schedules .get_advisor_overrides (link .organization_id ,meeting_type .advisor_membership_id ,padded_start ,padded_end ,)
            busy_windows =await uow .schedules .get_opaque_busy_windows (link .organization_id ,meeting_type .advisor_membership_id ,search_window ,now ,)
            slots =AvailabilityDomainService .compute_available_slots (rules =rules ,overrides =overrides ,busy_windows =busy_windows ,meeting_type =meeting_type ,start_date =start_date ,end_date =end_date ,now =now ,)
            return WeeklyAvailabilityResult (advisor_display_name =advisor_name ,meeting_type =meeting_type ,slots =slots ,)
    async def get_monthly_availability (self ,*,public_token :str ,year :int ,month :int ,viewer_timezone :str ,now :datetime ,)->MonthlyAvailabilityResult :
        """
        Computes daily slot counts and earliest start times for every day of (year, month)
        bucketed in the prospect's viewer_timezone.
        """
        if not (1 <=month <=12 ):
            raise InvalidSlotSelectionError ("Month must be between 1 and 12.")
        first_day =date (year ,month ,1 )
        last_day =date (year ,month ,calendar .monthrange (year ,month )[1 ])
        padded_start =first_day -timedelta (days =2 )
        padded_end =last_day +timedelta (days =2 )
        async with self ._uow as uow :
            link ,meeting_type ,advisor_name =await self ._resolve_link_and_lock_tenant (uow ,public_token ,now )
            search_window =TimeWindow (datetime .combine (padded_start ,time .min ,tzinfo =UTC ),datetime .combine (padded_end ,time .max ,tzinfo =UTC ),)
            rules =await uow .schedules .get_advisor_rules (link .organization_id ,meeting_type .advisor_membership_id )
            overrides =await uow .schedules .get_advisor_overrides (link .organization_id ,meeting_type .advisor_membership_id ,padded_start ,padded_end ,)
            busy_windows =await uow .schedules .get_opaque_busy_windows (link .organization_id ,meeting_type .advisor_membership_id ,search_window ,now ,)
            days =AvailabilityDomainService .compute_monthly_summary (rules =rules ,overrides =overrides ,busy_windows =busy_windows ,meeting_type =meeting_type ,year =year ,month =month ,viewer_timezone =viewer_timezone ,now =now ,)
            return MonthlyAvailabilityResult (advisor_display_name =advisor_name ,meeting_type =meeting_type ,days =days ,)
    async def acquire_slot_hold (self ,*,public_token :str ,slot_window :TimeWindow ,prospect_timezone :str ,idempotency_key :str ,now :datetime ,)->Booking :
        """
        1. Resolve link & lock tenant RLS.
        2. Check idempotency_key first so network retries return the existing hold instead of 409 Conflict.
        3. Verify slot_window is actually inside the advisor's open working hours (since DB GiST
           only checks collisions with other bookings/meetings, not weekly business hours).
        4. Insert the HELD booking into pg, where excl_bookings_no_advisor_overlap and
           trg_bookings_jit_evict_and_check_meetings atomically guard against race conditions.
        """
        async with self ._uow as uow :
            link ,meeting_type ,_ =await self ._resolve_link_and_lock_tenant (uow ,public_token ,now )
            existing =await uow .bookings .get_by_idempotency_key (link .organization_id ,idempotency_key )
            if existing is not None :
                return existing 
            meeting_type .validate_requested_slot (slot_window ,now )
            await self ._verify_slot_within_working_hours (uow =uow ,organization_id =link .organization_id ,meeting_type =meeting_type ,slot_window =slot_window ,now =now ,exclude_booking_id =None ,)
            booking =Booking .create_hold (booking_link =link ,meeting_type =meeting_type ,slot_window =slot_window ,prospect_timezone =prospect_timezone ,idempotency_key =idempotency_key ,now =now ,)
            await uow .bookings .add (booking )
            await uow .commit ()
            return booking 
    async def confirm_booking (self ,*,public_token :str ,booking_id :UUID ,email :str ,full_name :str ,phone :str |None =None ,company_name :str |None =None ,meeting_topic :str |None =None ,prospect_notes :str |None =None ,now :datetime ,)->ConfirmedBookingResult :
        """
        Atomically transitions a HELD booking to CONFIRMED in a transaction:
        1. Locks the HELD row with FOR UPDATE so concurrent requests cannot double-confirm.
        2. Validates the hold has not expired (now < hold_expires_at).
        3. Upserts public_prospects and links/provisions a clients record (status='provisioning').
        4. Creates the advisor's internal meetings row and pre-meeting AI Agent tasks row.
        5. Generates a cryptographic cancel_token (storing only its SHA-256 hash on bookings).
        """
        async with self ._uow as uow :
            (link ,meeting_type ,_advisor_name ,)=await self ._resolve_link_and_lock_tenant (uow ,public_token ,now )
            booking =await uow .bookings .get_by_id (link .organization_id ,link .subscription_id ,booking_id ,for_update =True ,)
            if booking is None or booking .booking_link_id !=link .id :
                raise HoldExpiredError ("Reservation hold not found for this booking link.")
            if booking .status !=BookingStatus .HELD :
                raise HoldExpiredError (f"Booking cannot be confirmed from status {booking .status }.")
            if booking .hold_expires_at is None or booking .hold_expires_at <=now :
                booking .status =BookingStatus .EXPIRED 
                await uow .bookings .save (booking )
                await uow .commit ()
                raise HoldExpiredError ("The reservation hold has expired. Please select a new slot.")
            (prospect_id ,client_id ,)=await uow .bookings .upsert_prospect_and_provision_client (organization_id =link .organization_id ,subscription_id =link .subscription_id ,advisor_membership_id =meeting_type .advisor_membership_id ,email =email ,full_name =full_name ,phone =phone ,company_name =company_name ,)
            booking .client_id =client_id 
            booking .meeting_topic =meeting_topic 
            booking .prospect_notes =prospect_notes 
            internal_meeting_id =await uow .bookings .create_internal_meeting (booking =booking ,meeting_type =meeting_type ,prospect_full_name =full_name ,prospect_email =email ,now =now ,)
            raw_cancel_token =secrets .token_urlsafe (32 )
            token_hash =hash_cancel_token (raw_cancel_token )
            booking .confirm (prospect_id =prospect_id ,client_id =client_id ,internal_meeting_id =internal_meeting_id ,cancel_token_hash =token_hash ,meeting_topic =meeting_topic ,prospect_notes =prospect_notes ,now =now ,)
            await uow .bookings .save (booking )
            if client_id is not None :
                await uow .outbox .enqueue_tuple_upserts (organization_id =link .organization_id ,aggregate_type ="client",aggregate_id =client_id ,tuples =[AuthzTupleSpec (user_key =f"subscription:{link .subscription_id }",relation ="subscription",object_key =f"client:{client_id }",),AuthzTupleSpec (user_key =f"membership:{meeting_type .advisor_membership_id }",relation ="primary_advisor",object_key =f"client:{client_id }",),],)
            meeting_tuples =[AuthzTupleSpec (user_key =f"subscription:{link .subscription_id }",relation ="subscription",object_key =f"meeting:{internal_meeting_id }",),AuthzTupleSpec (user_key =f"membership:{meeting_type .advisor_membership_id }",relation ="advisor",object_key =f"meeting:{internal_meeting_id }",),AuthzTupleSpec (user_key =f"membership:{meeting_type .advisor_membership_id }",relation ="organizer_membership",object_key =f"meeting:{internal_meeting_id }",),]
            if client_id is not None :
                meeting_tuples .append (AuthzTupleSpec (user_key =f"client:{client_id }",relation ="client",object_key =f"meeting:{internal_meeting_id }",))
            await uow .outbox .enqueue_tuple_upserts (organization_id =link .organization_id ,aggregate_type ="meeting",aggregate_id =internal_meeting_id ,tuples =meeting_tuples ,)
            notif =await uow .bookings .get_notification_context (organization_id =link .organization_id ,subscription_id =link .subscription_id ,booking_id =booking .id ,)
            await uow .commit ()
        clean_email =email .strip ().lower ()
        clean_name =full_name .strip ()
        manage_url =_build_manage_url (link .public_token ,raw_cancel_token )
        meeting_url =notif .meeting_url if notif is not None else None 
        email_tasks :list [Callable [[],None ]]=[lambda :booking_emails .send_booking_confirmation (to =clean_email ,recipient_name =clean_name ,start =booking .start_at ,timezone =booking .prospect_timezone ,meeting_url =meeting_url ,manage_url =manage_url ,)]
        if notif is not None and notif .advisor_email :
            advisor_email =notif .advisor_email 
            advisor_name =notif .advisor_name 
            advisor_tz =notif .advisor_timezone 
            email_tasks .append (lambda :booking_emails .send_advisor_booking_notice (advisor_email =advisor_email ,advisor_name =advisor_name ,client_name =clean_name ,client_email =clean_email ,start =booking .start_at ,advisor_timezone =advisor_tz ,meeting_url =meeting_url ,rescheduled =False ,))
        await _dispatch_emails (email_tasks )
        return ConfirmedBookingResult (booking =booking ,cancel_token =raw_cancel_token )
    async def reschedule_booking (self ,*,public_token :str ,raw_cancel_token :str ,new_slot_window :TimeWindow ,now :datetime ,)->Booking :
        """
        Atomically moves a confirmed booking to new_slot_window:
        1. Resolves link & locks tenant RLS.
        2. Looks up the booking by sha256(raw_cancel_token) with FOR UPDATE.
        3. Verifies new_slot_window is within working hours (excluding booking.id so the
           old slot doesn't block a slight 15-minute shift).
        4. Updates both bookings (slot_range, reserved_range) and meetings (scheduled_range)
           in the same transaction—PostgreSQL's GiST constraint guarantees the new slot is free.
        """
        token_hash =hash_cancel_token (raw_cancel_token )
        async with self ._uow as uow :
            link ,meeting_type ,_ =await self ._resolve_link_and_lock_tenant (uow ,public_token ,now )
            booking =await uow .bookings .get_by_cancel_token_hash (token_hash ,for_update =True )
            if (booking is None or booking .organization_id !=link .organization_id or booking .booking_link_id !=link .id or booking .meeting_type_id !=meeting_type .id ):
                raise InvalidCancellationTokenError ("Invalid or unknown management token.")
            meeting_type .validate_requested_slot (new_slot_window ,now )
            await self ._verify_slot_within_working_hours (uow =uow ,organization_id =link .organization_id ,meeting_type =meeting_type ,slot_window =new_slot_window ,now =now ,exclude_booking_id =booking .id ,)
            booking .reschedule (new_slot_window =new_slot_window ,meeting_type =meeting_type ,now =now ,)
            await uow .bookings .save (booking )
            if booking .internal_meeting_id is not None :
                await uow .bookings .update_internal_meeting_schedule (organization_id =booking .organization_id ,subscription_id =booking .subscription_id ,internal_meeting_id =booking .internal_meeting_id ,new_slot =new_slot_window ,)
            notif =await uow .bookings .get_notification_context (organization_id =booking .organization_id ,subscription_id =booking .subscription_id ,booking_id =booking .id ,)
            await uow .commit ()
        if notif is not None :
            manage_url =_build_manage_url (link .public_token ,raw_cancel_token )
            email_tasks :list [Callable [[],None ]]=[]
            if notif .prospect_email :
                prospect_email =notif .prospect_email 
                prospect_name =notif .prospect_name or "there"
                email_tasks .append (lambda :booking_emails .send_reschedule_notice (to =prospect_email ,recipient_name =prospect_name ,new_start =booking .start_at ,timezone =booking .prospect_timezone ,meeting_url =notif .meeting_url ,manage_url =manage_url ,))
            if notif .advisor_email :
                advisor_email =notif .advisor_email 
                advisor_name =notif .advisor_name 
                advisor_tz =notif .advisor_timezone 
                email_tasks .append (lambda :booking_emails .send_advisor_booking_notice (advisor_email =advisor_email ,advisor_name =advisor_name ,client_name =notif .prospect_name or "Client",client_email =notif .prospect_email or "",start =booking .start_at ,advisor_timezone =advisor_tz ,meeting_url =notif .meeting_url ,rescheduled =True ,))
            await _dispatch_emails (email_tasks )
        return booking 
    async def cancel_booking (self ,*,raw_cancel_token :str ,reason :str |None ,now :datetime ,)->Booking :
        """
        Validates the prospect's raw_cancel_token, marks the booking CANCELLED
        (which immediately removes it from PostgreSQL's partial GiST exclusion index
        WHERE status IN ('HELD', 'CONFIRMED')), cancels the advisor's internal meeting
        """
        token_hash =hash_cancel_token (raw_cancel_token )
        async with self ._uow as uow :
            await uow .set_tenant_context (None ,bypass_rls =True )
            booking =await uow .bookings .get_by_cancel_token_hash (token_hash ,for_update =True )
            if booking is None :
                raise InvalidCancellationTokenError ("Invalid or unknown cancellation token.")
            await uow .set_tenant_context (booking .organization_id ,bypass_rls =False )
            booking .cancel (reason =reason ,now =now )
            await uow .bookings .save (booking )
            if booking .internal_meeting_id is not None :
                await uow .bookings .cancel_internal_meeting (organization_id =booking .organization_id ,subscription_id =booking .subscription_id ,internal_meeting_id =booking .internal_meeting_id ,)
            notif =await uow .bookings .get_notification_context (organization_id =booking .organization_id ,subscription_id =booking .subscription_id ,booking_id =booking .id ,)
            await uow .commit ()
        if notif is not None :
            email_tasks :list [Callable [[],None ]]=[]
            if notif .prospect_email :
                prospect_email =notif .prospect_email 
                prospect_name =notif .prospect_name or "there"
                email_tasks .append (lambda :booking_emails .send_cancellation_notice (to =prospect_email ,recipient_name =prospect_name ,start =booking .start_at ,timezone =booking .prospect_timezone ,reason =reason ,))
            if notif .advisor_email :
                advisor_email =notif .advisor_email 
                advisor_name =notif .advisor_name 
                advisor_tz =notif .advisor_timezone 
                email_tasks .append (lambda :booking_emails .send_advisor_cancellation_notice (advisor_email =advisor_email ,advisor_name =advisor_name ,client_name =notif .prospect_name or "Client",client_email =notif .prospect_email ,start =booking .start_at ,advisor_timezone =advisor_tz ,reason =reason ,))
            await _dispatch_emails (email_tasks )
        return booking 
    @staticmethod 
    async def _verify_slot_within_working_hours (*,uow :AbstractUnitOfWork ,organization_id :UUID ,meeting_type :MeetingType ,slot_window :TimeWindow ,now :datetime ,exclude_booking_id :UUID |None ,)->None :
        """
        Ensures a requested slot falls on an actual bookable grid boundary inside the
        advisor's open working hours (and does not collide with known busy windows).
        """
        target_date =slot_window .start_at .date ()
        padded_start =target_date -timedelta (days =1 )
        padded_end =target_date +timedelta (days =1 )
        search_window =TimeWindow (datetime .combine (padded_start ,time .min ,tzinfo =UTC ),datetime .combine (padded_end ,time .max ,tzinfo =UTC ),)
        rules =await uow .schedules .get_advisor_rules (organization_id ,meeting_type .advisor_membership_id )
        overrides =await uow .schedules .get_advisor_overrides (organization_id ,meeting_type .advisor_membership_id ,padded_start ,padded_end ,)
        busy_windows =await uow .schedules .get_opaque_busy_windows (organization_id ,meeting_type .advisor_membership_id ,search_window ,now ,exclude_booking_id =exclude_booking_id ,)
        available_slots =AvailabilityDomainService .compute_available_slots (rules =rules ,overrides =overrides ,busy_windows =busy_windows ,meeting_type =meeting_type ,start_date =padded_start ,end_date =padded_end ,now =now ,)
        if not any (s .slot_window ==slot_window for s in available_slots ):
            raise InvalidSlotSelectionError ("Requested time slot is outside the advisor's available schedule or already taken.")

# === /home/lugia/code/soen490/orbit/backend/app/services/sla_cal.py ===
from datetime import UTC ,datetime ,timedelta 
from enum import Enum 
from zoneinfo import ZoneInfo ,ZoneInfoNotFoundError 
SLA_WINDOW =timedelta (hours =24 )
class UrgencyState (Enum ):
    DUE_NOW ="DUE_NOW"
    UPCOMING ="UPCOMING"
    RESOLVED ="RESOLVED"
FRIDAY_WEEKDAY =4 
URGENCY_COLOR ={UrgencyState .DUE_NOW :"Red",UrgencyState .UPCOMING :"Yellow",UrgencyState .RESOLVED :"Green",}
def get_timezone (location :str ):
    if not location :
        return ZoneInfo ("UTC")
    try :
        return ZoneInfo (location )
    except ZoneInfoNotFoundError :
        raise ValueError (f"Unknown timezone: {location }")
    except ValueError :
        raise ValueError (f"Unknown timezone: {location }")
def force_utc (date_time :datetime )->datetime :
    if date_time .tzinfo is None or date_time .utcoffset ()is None :
        raise ValueError ("Datetime must be timezone-aware")
    return date_time .astimezone (UTC )
def force_timezone_on_DB_return (date_time :datetime ,tz :ZoneInfo ):
    if date_time .tzinfo is None or date_time .utcoffset ()is None :
        raise ValueError ("Database returned a naive datetime")
    return date_time .astimezone (tz )
def count_timedelta_between_dates (start_dt :datetime ,end_dt :datetime ,tz :ZoneInfo ):
    adjusted_start_dt =start_dt .astimezone (tz )
    adjusted_end_dt =end_dt .astimezone (tz )
    if adjusted_start_dt >adjusted_end_dt :
        return timedelta (0 )
    if adjusted_end_dt .weekday ()>FRIDAY_WEEKDAY :
        added_days =timedelta (days =(3 -(adjusted_end_dt .weekday ()-FRIDAY_WEEKDAY )))
        adjusted_end_dt =(adjusted_end_dt +added_days ).replace (hour =0 ,minute =0 ,second =0 ,microsecond =0 )
    if adjusted_start_dt .weekday ()>FRIDAY_WEEKDAY :
        added_days =timedelta (days =(3 -(adjusted_start_dt .weekday ()-FRIDAY_WEEKDAY )))
        adjusted_start_dt =(adjusted_start_dt +added_days ).replace (hour =0 ,minute =0 ,second =0 ,microsecond =0 )
    current_date =adjusted_start_dt .date ()
    end_date =adjusted_end_dt .date ()
    weekend_days =0 
    while current_date <end_date :
        if current_date .weekday ()>=5 :
            weekend_days +=1 
        current_date +=timedelta (days =1 )
    time_between_dates =(adjusted_end_dt -adjusted_start_dt )-timedelta (days =weekend_days )
    return time_between_dates 
def compute_urgency (status :str ,due_date :datetime |None ,tz :ZoneInfo ,now :datetime |None =None ,)->UrgencyState :
    if status in ("completed","cancelled","failed"):
        return UrgencyState .RESOLVED 
    if due_date is None :
        return UrgencyState .UPCOMING 
    now =now or datetime .now (UTC )
    if force_utc (due_date )<=force_utc (now ):
        return UrgencyState .DUE_NOW 
    if count_timedelta_between_dates (now ,due_date ,tz )<=SLA_WINDOW :
        return UrgencyState .DUE_NOW 
    return UrgencyState .UPCOMING

# === /home/lugia/code/soen490/orbit/backend/app/services/tasks.py ===
from __future__ import annotations 
import asyncio 
from datetime import datetime ,time ,timedelta 
from uuid import UUID ,uuid7 
from app .dependencies .authentication import AuthPrincipal 
from app .domain .authorization import AbstractAuthorizer ,PrimaryAdvisorAuthorizer 
from app .domain .entities import AuthzTupleSpec ,Task 
from app .domain .enums import (OnboardingStage ,TaskCategory ,TaskPriority ,TaskStatus ,TaskType ,)
from app .domain .structs import PriorityActionCandidate ,TaskListItem 
from app .domain .uow import AbstractUnitOfWork 
from app .services .ai_suggestions import get_ai_gateway ,get_suggestions 
from app .services .priority_actions import (ACTIVE_STATUSES ,HIGH_PRIORITY_WINDOW_DAYS ,RankedPriorityAction ,rank_priority_actions ,)
from app .services .sla_cal import get_timezone 
UNSET =object ()
class TaskService :
    def __init__ (self ,uow :AbstractUnitOfWork ,authorizer :AbstractAuthorizer |None =None ,)->None :
        self ._uow =uow 
        self ._authorizer =authorizer or PrimaryAdvisorAuthorizer ()
    async def list_tasks (self ,principal :AuthPrincipal ,*,client_id :UUID |None =None ,task_type :TaskType |None =None ,category :TaskCategory |None =None ,task_status :TaskStatus |None =None ,priority :TaskPriority |None =None ,limit :int =50 ,offset :int =0 ,)->list [TaskListItem ]:
        async with self ._uow as uow :
            await uow .set_tenant_context (principal .organization_id ,actor_id =principal .actor_id ,actor_type =principal .actor_type ,)
            if client_id is not None :
                client =await uow .clients .get_by_id (principal .organization_id ,principal .subscription_id ,client_id ,advisor_membership_id =principal .membership_id ,)
                await self ._authorizer .require_client_access (actor_membership_id =principal .membership_id ,organization_id =principal .organization_id ,client =client ,relation ="can_view",)
            return await uow .tasks .list_for_advisor (principal .organization_id ,principal .subscription_id ,principal .membership_id ,client_id =client_id ,task_type =task_type ,category =category ,task_status =task_status ,priority =priority ,limit =limit ,offset =offset ,)
    async def get_task (self ,principal :AuthPrincipal ,*,task_id :UUID )->Task :
        async with self ._uow as uow :
            await uow .set_tenant_context (principal .organization_id ,actor_id =principal .actor_id ,actor_type =principal .actor_type ,)
            fetched =await uow .tasks .get_by_id (principal .organization_id ,principal .subscription_id ,task_id ,)
            return await self ._authorizer .require_task_access (actor_membership_id =principal .membership_id ,organization_id =principal .organization_id ,task =fetched ,relation ="can_view",)
    async def create_task (self ,principal :AuthPrincipal ,*,title :str ,task_type :TaskType =TaskType .GENERAL ,category :TaskCategory =TaskCategory .PRESENTATIONS ,description :str |None =None ,client_id :UUID |None =None ,meeting_id :UUID |None =None ,priority :TaskPriority =TaskPriority .MEDIUM ,onboarding_stage :OnboardingStage |None =None ,due_at :datetime |None =None ,task_status :TaskStatus =TaskStatus .TODO ,last_contacted_at :datetime |None =None ,now :datetime ,)->Task :
        async with self ._uow as uow :
            await uow .set_tenant_context (principal .organization_id ,actor_id =principal .actor_id ,actor_type =principal .actor_type ,)
            client =None 
            if client_id is not None :
                fetched_client =await uow .clients .get_by_id (principal .organization_id ,principal .subscription_id ,client_id ,advisor_membership_id =principal .membership_id ,for_update =last_contacted_at is not None ,)
                client =await self ._authorizer .require_client_access (actor_membership_id =principal .membership_id ,organization_id =principal .organization_id ,client =fetched_client ,relation ="can_create",)
            if meeting_id is not None :
                fetched_meeting =await uow .meetings .get_by_id (principal .organization_id ,principal .subscription_id ,meeting_id ,advisor_membership_id =principal .membership_id ,)
                await self ._authorizer .require_meeting_access (actor_membership_id =principal .membership_id ,organization_id =principal .organization_id ,meeting =fetched_meeting ,relation ="can_edit",)
            task =Task (id =uuid7 (),organization_id =principal .organization_id ,subscription_id =principal .subscription_id ,advisor_membership_id =principal .membership_id ,assignee_membership_id =principal .membership_id ,assigned_at =now ,client_id =client_id ,meeting_id =meeting_id ,task_type =task_type ,category =category ,title =title ,description =description ,priority =priority ,onboarding_stage =onboarding_stage ,due_at =due_at ,task_status =task_status ,completed_at =now if task_status ==TaskStatus .COMPLETED else None ,)
            await uow .tasks .add (task )
            if client is not None and last_contacted_at is not None :
                client .last_contacted_at =last_contacted_at 
                await uow .clients .save (client )
            await uow .outbox .enqueue_tuple_upserts (organization_id =principal .organization_id ,aggregate_type ="task",aggregate_id =task .id ,tuples =self ._task_tuples (task ),)
            await uow .commit ()
            return task 
    async def update_task (self ,principal :AuthPrincipal ,*,task_id :UUID ,title :str |None =None ,category :TaskCategory |None =None ,description :str |object =UNSET ,priority :TaskPriority |None =None ,onboarding_stage :OnboardingStage |object =UNSET ,due_at :datetime |object =UNSET ,task_status :TaskStatus |None =None ,expected_version :int |None =None ,now :datetime ,)->Task :
        async with self ._uow as uow :
            await uow .set_tenant_context (principal .organization_id ,actor_id =principal .actor_id ,actor_type =principal .actor_type ,)
            fetched =await uow .tasks .get_by_id (principal .organization_id ,principal .subscription_id ,task_id ,for_update =True ,)
            task =await self ._authorizer .require_task_access (actor_membership_id =principal .membership_id ,organization_id =principal .organization_id ,task =fetched ,relation ="can_edit",)
            version_to_check =(expected_version if expected_version is not None else task .version )
            if title is not None :
                task .title =title 
            if category is not None :
                task .category =category 
            if description is not UNSET :
                task .description =(str (description ).strip ()if description is not None else None )
            if priority is not None :
                task .priority =priority 
            if onboarding_stage is not UNSET :
                task .onboarding_stage =onboarding_stage 
            if due_at is not UNSET :
                task .due_at =due_at 
            if task_status is not None :
                task .transition_status (task_status ,now =now )
            task .__post_init__ ()
            await uow .tasks .save (task ,expected_version =version_to_check )
            await uow .commit ()
            return task 
    async def delete_task (self ,principal :AuthPrincipal ,*,task_id :UUID ,now :datetime ,)->None :
        async with self ._uow as uow :
            await uow .set_tenant_context (principal .organization_id ,actor_id =principal .actor_id ,actor_type =principal .actor_type ,)
            fetched =await uow .tasks .get_by_id (principal .organization_id ,principal .subscription_id ,task_id ,for_update =True ,)
            task =await self ._authorizer .require_task_access (actor_membership_id =principal .membership_id ,organization_id =principal .organization_id ,task =fetched ,relation ="can_delete",)
            expected_version =task .version 
            task .soft_delete (now =now )
            await uow .tasks .save (task ,expected_version =expected_version )
            await uow .outbox .enqueue_tuple_revocations (organization_id =principal .organization_id ,aggregate_type ="task",aggregate_id =task .id ,tuples =self ._task_tuples (task ),aggregate_version =task .version ,)
            await uow .commit ()
    async def _load_ranked_priority_actions (self ,principal :AuthPrincipal ,*,now :datetime ,user_timezone :str |None =None ,)->tuple [list [RankedPriorityAction ],dict [UUID ,PriorityActionCandidate ]]:
        async with self ._uow as uow :
            await uow .set_tenant_context (principal .organization_id ,actor_id =principal .actor_id ,actor_type =principal .actor_type ,)
            tz_name =user_timezone 
            if tz_name is None :
                profile =await uow .advisors .get_by_membership_id (principal .organization_id ,principal .membership_id )
                tz_name =profile .timezone if profile is not None else "America/Toronto"
            tz =get_timezone (tz_name )
            today =now .astimezone (tz ).date ()
            horizon_end =datetime .combine (today +timedelta (days =HIGH_PRIORITY_WINDOW_DAYS +1 ),time .min ,tzinfo =tz ,)
            candidates =await uow .tasks .list_priority_action_candidates (principal .organization_id ,principal .subscription_id ,principal .membership_id ,due_before_or_at =horizon_end ,active_statuses =ACTIVE_STATUSES ,)
        ranked =rank_priority_actions (candidates ,today =today ,tz =tz )
        return ranked ,{c .task_id :c for c in candidates }
    async def list_priority_actions (self ,principal :AuthPrincipal ,*,now :datetime ,user_timezone :str |None =None ,)->list [RankedPriorityAction ]:
        ranked ,_ =await self ._load_ranked_priority_actions (principal ,now =now ,user_timezone =user_timezone )
        return ranked 
    async def get_priority_action_suggestions (self ,principal :AuthPrincipal ,*,now :datetime ,user_timezone :str |None =None ,)->dict :
        ranked ,candidates_by_id =await self ._load_ranked_priority_actions (principal ,now =now ,user_timezone =user_timezone )
        suggestion_inputs =[]
        for action in ranked :
            source =candidates_by_id .get (action .task_id )
            suggestion_inputs .append ({"follow_up_id":str (action .task_id ),"client_name":action .client_name ,"client_email":source .client_email if source else None ,"client_phone_number":(source .client_phone_number if source else None ),"client_address":source .client_address if source else None ,"client_occupation":source .client_occupation if source else None ,"reason":action .title ,"financial_planning_stage":(action .onboarding_stage .value if action .onboarding_stage is not None else None ),"priority":action .priority .value ,"urgency_reason":action .urgency_reason ,})
        return await asyncio .to_thread (get_suggestions ,suggestion_inputs ,get_ai_gateway ())
    @staticmethod 
    def _task_tuples (task :Task )->list [AuthzTupleSpec ]:
        tuples =[AuthzTupleSpec (user_key =f"subscription:{task .subscription_id }",relation ="subscription",object_key =f"task:{task .id }",)]
        if task .client_id is not None :
            tuples .append (AuthzTupleSpec (user_key =f"client:{task .client_id }",relation ="client",object_key =f"task:{task .id }",))
        if task .meeting_id is not None :
            tuples .append (AuthzTupleSpec (user_key =f"meeting:{task .meeting_id }",relation ="meeting",object_key =f"task:{task .id }",))
        if task .advisor_membership_id is not None :
            tuples .append (AuthzTupleSpec (user_key =f"membership:{task .advisor_membership_id }",relation ="advisor",object_key =f"task:{task .id }",))
        if task .assignee_membership_id is not None :
            tuples .append (AuthzTupleSpec (user_key =f"membership:{task .assignee_membership_id }",relation ="assignee_membership",object_key =f"task:{task .id }",))
        return tuples

