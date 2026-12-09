// Summarize one set of reports across the overview and statistics screens.
export function summarize(rows) {
  const departments = new Map();
  const buildings = new Map();
  const priorities = new Map();
  let resolved = 0;
  let working = 0;
  let students = 0;
  let critical = 0;
  for (const item of rows) {
    const finished = item.status === "Resolved";
    const dept = departments.get(item.department) ??
      { label: item.department, count: 0, done: 0 };
    dept.count += 1;
    dept.done += Number(finished);
    departments.set(item.department, dept);
    buildings.set(item.building, (buildings.get(item.building) ?? 0) + 1);
    priorities.set(item.priority, (priorities.get(item.priority) ?? 0) + 1);
    // Include every affected student in the public report counts.
    resolved += Number(finished);
    working += Number(item.status === "In Progress");
    students += item.affected_students;
    critical += Number(item.priority === "CRITICAL" && !finished);
  }
  // Guard the empty dataset before computing the completion ratio.
  const rate = rows.length ? resolved / rows.length : 0;
  return {
    total: rows.length, resolved, working, students, critical, rate, priorities,
    departments: [...departments.values()],
    buildings: [...buildings].map(([label, count]) => ({ label, count })),
  };
}
