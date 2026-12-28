# Architectural Decisions — SupportFlow

## 1. Team-Based Ticket Assignment
- **Decision**: Use predefined teams (`human_support`, `billing_team`, `tech_ops`, `sales_team`) for ticket assignment.
- **Rationale**: Keeps the workflow simple without requiring a full staff/employee directory before core triage is complete.

## 2. JWT Authentication & Basic RBAC
- **Decision**: Implement HS256 JWT authentication with `customer`, `agent`, and `admin` roles.
- **Rules**:
  - `customer`: can create and view only their own conversations.
  - `agent`: can access the Agent Console, view all conversations/tickets, and resolve/reopen tickets.
  - `admin`: full access including ticket team assignment.

## 3. Database-Backed Demo Tools
- **Decision**: Keep `check_site_status()` and `book_sales_call()` backed by PostgreSQL demo tables rather than live HTTP uptime probes or external calendar APIs.

## 4. Duplicate Escalation Protection
- **Decision**: When a conversation already has an `open` ticket, repeated human escalation requests reuse the existing ticket reference instead of creating duplicate tickets.
