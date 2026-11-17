from enum import Enum


class UserRole(str, Enum):
    """Four-tier RBAC model per PRD Section 3, 4.1, and 10.1."""

    VIEWER = "viewer"
    PLANNER = "planner"
    LEADER = "leader"
    ADMIN = "admin"
