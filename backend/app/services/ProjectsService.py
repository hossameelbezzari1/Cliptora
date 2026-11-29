from fastapi import APIRouter, Depends, HTTPException

from sqlalchemy import func, select

from sqlalchemy.orm import Session

from app.http.Dependencies import owned_project

from app.core.Database import get_db

from app.core.Security import current_user

from app.models import (
    Clip,
    Project,
    Track,
    User,
    WorkflowDefinition,
    WorkflowProjectLink,
)

from uuid import uuid4

from app.http.requests.ProjectRequest import ProjectIn
from app.http.resources.ProjectResource import ProjectOut

from app.repositories.ProjectRepository import ProjectRepository


class ProjectsService:
    """Business operations previously mixed into API routes."""

    @staticmethod
    def _sync_workflows(
        db: Session,
        project: Project,
        workflow_ids: list[int] | None,
    ) -> None:
        if workflow_ids is None:
            return
        target = set(workflow_ids)
        owned = set(db.scalars(
            select(WorkflowDefinition.id).where(
                WorkflowDefinition.user_id == project.owner_id,
                WorkflowDefinition.id.in_(target),
            )
        ).all()) if target else set()
        if target != owned:
            raise HTTPException(404, 'One or more workflows were not found')

        links = db.scalars(
            select(WorkflowProjectLink).where(
                WorkflowProjectLink.project_id == project.id,
                WorkflowProjectLink.user_id == project.owner_id,
            )
        ).all()
        current = {link.workflow_id: link for link in links}

        for workflow_id, link in current.items():
            if workflow_id in target:
                continue
            remaining = db.scalar(
                select(func.count(WorkflowProjectLink.id)).where(
                    WorkflowProjectLink.workflow_id == workflow_id,
                    WorkflowProjectLink.project_id != project.id,
                )
            ) or 0
            if remaining == 0:
                raise HTTPException(
                    422,
                    'A workflow must remain linked to at least one project',
                )
            definition = db.get(WorkflowDefinition, workflow_id)
            if definition is not None and definition.project_id == project.id:
                replacement = db.scalar(
                    select(WorkflowProjectLink.project_id).where(
                        WorkflowProjectLink.workflow_id == workflow_id,
                        WorkflowProjectLink.project_id != project.id,
                    ).order_by(WorkflowProjectLink.project_id)
                )
                definition.project_id = replacement
            db.delete(link)

        for workflow_id in target - current.keys():
            db.add(WorkflowProjectLink(
                workflow_id=workflow_id,
                project_id=project.id,
                user_id=project.owner_id,
            ))

    def listing(self, db:Session=Depends(get_db),user:User=Depends(current_user)):
        return ProjectRepository(db).list_for_user(user.id)

    def create(self, data:ProjectIn,db:Session=Depends(get_db),user:User=Depends(current_user)):
        values=data.model_dump(exclude={'workflow_ids'})
        p=Project(owner_id=user.id,**values);ProjectRepository(db).add(p)
        for position in range(3):
            db.add(Track(project_id=p.id,client_id=str(uuid4()),name=f'Layer {position+1}',type='mixed',position=position,hidden=False,muted=False,locked=False))
        self._sync_workflows(db,p,data.workflow_ids)
        db.commit();db.refresh(p);return p

    def get(self, project:Project=Depends(owned_project)):
        return project

    def update(self, data:ProjectIn,project:Project=Depends(owned_project),db:Session=Depends(get_db)):
        for key,val in data.model_dump(exclude={'workflow_ids'}).items(): setattr(project,key,val)
        self._sync_workflows(db,project,data.workflow_ids)
        db.commit();db.refresh(project);return project

    def remove(self, project:Project=Depends(owned_project),db:Session=Depends(get_db)):
        links = db.scalars(select(WorkflowProjectLink).where(
            WorkflowProjectLink.project_id == project.id,
            WorkflowProjectLink.user_id == project.owner_id,
        )).all()
        for link in links:
            others = db.scalars(select(WorkflowProjectLink).where(
                WorkflowProjectLink.workflow_id == link.workflow_id,
                WorkflowProjectLink.project_id != project.id,
            )).all()
            definition = db.get(WorkflowDefinition, link.workflow_id)
            if not others:
                if definition is not None:
                    db.delete(definition)
            elif definition is not None and definition.project_id == project.id:
                definition.project_id = min(item.project_id for item in others)
        db.delete(project);db.commit()

    def duplicate(self, project:Project=Depends(owned_project),db:Session=Depends(get_db)):
        clone=Project(owner_id=project.owner_id,name=f'{project.name} (copy)'[:160],width=project.width,height=project.height,fps=project.fps)
        db.add(clone);db.flush()
        for position in range(3):
            db.add(Track(project_id=clone.id,client_id=str(uuid4()),name=f'Layer {position+1}',type='mixed',position=position,hidden=False,muted=False,locked=False))
        workflow_ids = db.scalars(select(WorkflowProjectLink.workflow_id).where(
            WorkflowProjectLink.project_id == project.id,
            WorkflowProjectLink.user_id == project.owner_id,
        )).all()
        self._sync_workflows(db,clone,list(workflow_ids))
        db.commit();db.refresh(clone);return clone
