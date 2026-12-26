// The first check: a few questions that find where a new child should start.
// Each answer settles a skill and everything before or after it on the map, so a few skills are enough.
// The numbers were set with scripts/measure.py: about 9 questions, and few children start too high.
export const MOST = 5; // skills asked about
export const EACH = 3; // questions for each skill, stopping at the first wrong one

const reach = (links, from) => {
  const found = new Set(), queue = [from];
  while (queue.length) for (const next of links(queue.pop())) if (!found.has(next)) { found.add(next); queue.push(next); }
  return found;
};

export function firstCheck(skills, starting, classLevel) {
  let open = starting.filter((skill) => skills[skill]?.level <= classLevel);
  const before = (skill) => reach((s) => skills[s].needs.filter((need) => skills[need]), skill);
  const after = (skill) => reach((s) => open.filter((other) => skills[other].needs.includes(s)), skill);
  const failed = [];
  let asked = 0;
  return {
    // The skill that settles the most, whichever way it is answered.
    next() {
      if (asked >= MOST) return null;
      const worth = (skill) => Math.min([...before(skill)].filter((s) => open.includes(s)).length, after(skill).size);
      return [...open].sort((a, b) => worth(b) - worth(a) || skills[b].level - skills[a].level)[0] ?? null;
    },
    answer(skill, passed) {
      asked++;
      if (!passed) failed.push(skill);
      const settled = passed ? before(skill) : after(skill);
      open = open.filter((other) => other !== skill && !settled.has(other));
    },
    // Used only until the server, which knows the whole map, says what comes first.
    start: () => failed.at(-1) ?? open[0] ?? null,
  };
}
