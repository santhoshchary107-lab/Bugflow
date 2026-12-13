-- Run this in pgAdmin's Query Tool while connected to the database
-- that already contains Ravi and the Online Shopping Application project.

INSERT INTO workflow_states (state_name, sequence_number)
VALUES
    ('In Progress', 2),
    ('Testing', 3),
    ('Resolved', 4)
ON CONFLICT (state_name) DO NOTHING;

WITH base AS (
    SELECT u.id AS user_id, p.id AS project_id
    FROM users u
    CROSS JOIN projects p
    WHERE u.name = 'Ravi'
      AND p.name = 'Online Shopping Application'
    ORDER BY u.id, p.id
    LIMIT 1
), tickets(issue_key, title, description, issue_type, severity, priority, status_name, component) AS (
    VALUES
        ('BUG-002', 'Payment fails after checkout', 'Checkout shows an error after the customer submits payment.', 'Bug', 'Critical', 'High', 'Open', 'Checkout'),
        ('BUG-003', 'Cart total does not refresh', 'The displayed total stays unchanged after changing item quantities.', 'Bug', 'Medium', 'Medium', 'In Progress', 'Shopping cart'),
        ('BUG-004', 'Login page freezes on submit', 'The login page stops responding after the user submits valid credentials.', 'Bug', 'High', 'High', 'Testing', 'Authentication'),
        ('BUG-005', 'Address form accepts invalid postal code', 'The delivery address form accepts a postal code with invalid characters.', 'Bug', 'Medium', 'Medium', 'Open', 'Checkout'),
        ('BUG-006', 'Product search returns a blank list', 'Searching for a product that exists sometimes displays no results.', 'Bug', 'Low', 'Low', 'Resolved', 'Search')
), new_tickets AS (
    SELECT t.*, b.user_id, b.project_id
    FROM tickets t
    CROSS JOIN base b
    WHERE NOT EXISTS (
        SELECT 1 FROM issues existing WHERE existing.issue_key = t.issue_key
    )
)
INSERT INTO issues (
    id, created_date, is_duplicate, issue_key, issue_type, priority,
    reopen_count, severity, title, updated_date, created_by, project_id,
    status_id, description, assigned_to, component
)
SELECT
    COALESCE((SELECT MAX(id) FROM issues), 0)
        + ROW_NUMBER() OVER (ORDER BY n.issue_key),
    CURRENT_DATE,
    FALSE,
    n.issue_key,
    n.issue_type,
    n.priority,
    0,
    n.severity,
    n.title,
    CURRENT_DATE,
    n.user_id,
    n.project_id,
    ws.id,
    n.description,
    n.user_id,
    n.component
FROM new_tickets n
JOIN workflow_states ws ON ws.state_name = n.status_name;

-- Verify the added tickets in pgAdmin's Data Output.
SELECT i.issue_key, i.title, ws.state_name AS status, i.priority,
       p.name AS project, u.name AS assigned_to
FROM issues i
JOIN workflow_states ws ON ws.id = i.status_id
JOIN projects p ON p.id = i.project_id
LEFT JOIN users u ON u.id = i.assigned_to
WHERE i.issue_key IN ('BUG-002', 'BUG-003', 'BUG-004', 'BUG-005', 'BUG-006')
ORDER BY i.issue_key;
