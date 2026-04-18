---
trigger: model_decision
description: >-
  When working on prisma migrations — specifically when alter table,
  drop column, prisma db push, prisma migrate, prisma migrate deploy,
  prisma migrate dev, schema.prisma. Read past mistakes before
  proceeding to avoid repeating known errors in this area.
---

# Learned: Prisma Migrations

**Before working on prisma migrations, review these past mistakes.**

## Mistakes and corrections (2)

- ❌ Ran migrate without checking for data loss → ✅ Run `prisma migrate diff --preview` first
- ❌ Used db push in production → ✅ Always use `prisma migrate deploy` in prod

## Full context

`.memory/mistakes/prisma-migrations.md`

## New mistakes

When you make a new mistake in this area, use **Edit** to append a
mistake entry to `.memory/mistakes/prisma-migrations.md`, then use **Read**
on this rule file and **Edit** to add the new ❌→✅ line to the
summary above. Also use **Edit** to update the count.
