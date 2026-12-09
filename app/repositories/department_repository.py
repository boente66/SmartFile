class DepartmentRepository:
    def __init__(self, database):
        self.database = database

    def list(self, organization_id):
        return self.database.fetch_all('SELECT * FROM departments WHERE organization_id=? ORDER BY name', (organization_id,))

    def get(self, organization_id, department_id):
        return self.database.fetch_one('SELECT * FROM departments WHERE organization_id=? AND id=?', (organization_id, department_id))

    def members(self, organization_id, department_id):
        return self.database.fetch_all('''SELECT u.id, u.username, u.display_name FROM department_members d
            JOIN organization_members m ON m.organization_id=d.organization_id AND m.user_id=d.user_id
            JOIN users u ON u.id=d.user_id WHERE d.organization_id=? AND d.department_id=? AND m.status='ACTIVE'
            ORDER BY u.display_name''', (organization_id, department_id))

    def create(self, organization_id, name, manager):
        return self.database.execute_query('INSERT INTO departments(organization_id,name,manager_user_id) VALUES(?,?,?)', (organization_id, name, manager)).lastrowid

    def update(self, organization_id, department_id, name, manager):
        self.database.execute_query('UPDATE departments SET name=?,manager_user_id=? WHERE organization_id=? AND id=?', (name, manager, organization_id, department_id))

    def assign(self, organization_id, department_id, user_id):
        self.database.execute_query('''INSERT INTO department_members(organization_id,department_id,user_id) VALUES(?,?,?)
            ON CONFLICT(organization_id,user_id) DO UPDATE SET department_id=excluded.department_id''', (organization_id, department_id, user_id))
