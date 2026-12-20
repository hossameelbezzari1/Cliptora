from fastapi import BackgroundTasks, Cookie, Depends, HTTPException, Response

from sqlalchemy import select, delete

from sqlalchemy.orm import Session

from app.core.Database import get_db

from app.core.Config import settings

from app.core.Security import (CSRF_COOKIE, SESSION_COOKIE, create_csrf, current_user, digest, new_session, password_hash, set_cookie)

from app.models import User, PasswordReset, Session as LoginSession

from app.models.Timestamps import now

from app.http.requests.AuthRequest import RegisterIn, LoginIn, ForgotIn, ResetIn
from app.repositories.UserRepository import UserRepository
from app.services.PasswordRecovery import deliver_link, issue_link, recovery_mode


class AuthService:
    """Business operations previously mixed into API routes."""

    def csrf(self, response: Response):
        token = create_csrf()
        set_cookie(response, CSRF_COOKIE, token, 60*60*24)
        return {'csrf_token':token}

    def register(self, data: RegisterIn, response: Response, db: Session = Depends(get_db)):
        email = data.email.strip().lower()
        if '@' not in email:
            raise HTTPException(422, 'Invalid email.')
        if UserRepository(db).by_email(email):
            raise HTTPException(409, 'This email is already registered.')
        user = User(email=email,display_name=data.display_name.strip(),password_hash=password_hash.hash(data.password))
        db.add(user); db.commit(); db.refresh(user)
        session = new_session(db,user)
        set_cookie(response, SESSION_COOKIE, session, settings().session_days*86400)
        return user

    def login(self, data: LoginIn, response: Response, db: Session=Depends(get_db)):
        user = UserRepository(db).by_email(data.email)
        if not user or not password_hash.verify(data.password,user.password_hash):
            raise HTTPException(401,'Incorrect email or password.')
        token = new_session(db,user)
        set_cookie(response,SESSION_COOKIE,token,settings().session_days*86400)
        return user

    def me(self, user: User=Depends(current_user)):
        return user

    def logout(self, response: Response, session: str|None=Cookie(default=None,alias=SESSION_COOKIE), db:Session=Depends(get_db)):
        if session:
            db.execute(delete(LoginSession).where(LoginSession.token_hash==digest(session)))
            db.commit()
        response.delete_cookie(SESSION_COOKIE,path='/')
        response.status_code=204

    def forgot(self, data: ForgotIn, tasks: BackgroundTasks, db: Session = Depends(get_db)):
        config = settings()
        mode = recovery_mode(config)
        if mode is None:
            raise HTTPException(503, 'Password recovery is unavailable. Please contact the administrator.')
        result = {'message': 'If this email is registered, check your inbox for a recovery link.'}
        if mode == 'smtp':
            tasks.add_task(deliver_link, db.get_bind(), config, data.email)
        else:
            issued = issue_link(db, data.email, throttle=False)
            if issued:
                result['dev_reset_token'] = issued[1]
        return result

    def reset(self, data: ResetIn, db: Session = Depends(get_db)):
        token_hash = digest(data.token)
        invalid = HTTPException(400, 'Recovery link is invalid or expired.')
        user_id = db.scalar(select(PasswordReset.user_id).where(
            PasswordReset.token_hash == token_hash, PasswordReset.expires_at > now(),
        ))
        if user_id is None:
            raise invalid
        user = db.get(User, user_id, with_for_update=True)
        if not user:
            raise invalid
        # Claim the link once, including when two reset submissions overlap.
        claimed = db.execute(delete(PasswordReset).where(
            PasswordReset.token_hash == token_hash, PasswordReset.user_id == user_id,
            PasswordReset.expires_at > now(),
        ))
        if claimed.rowcount != 1:
            db.rollback()
            raise invalid
        user.password_hash = password_hash.hash(data.password)
        db.execute(delete(PasswordReset).where(PasswordReset.user_id == user_id))
        db.execute(delete(LoginSession).where(LoginSession.user_id == user_id))
        db.commit()
        return {'message':'Password changed. Please sign in.'}
