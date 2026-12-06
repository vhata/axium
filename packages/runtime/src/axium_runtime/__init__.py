"""Execute trusted local controllers through the player protocol.

Subprocesses are not a security sandbox. The caller owns authority checks,
tick coordination and committing provisional replacement deployments.
"""

from .runtime import Deployment, Diagnostic, ExecutionLimits, Invocation, Software, execute

__all__ = ["Deployment", "Diagnostic", "ExecutionLimits", "Invocation", "Software", "execute"]
