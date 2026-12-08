import bcrypt from 'bcryptjs';
import { connectDb, closeDb, collections, logger } from '@preander/shared';

/**
 * Создание/обновление пользователя кабинета (см. ТЗ §7, TODO §12.6).
 * Использование: npm run seed:user -- <login> <password> [role]
 */
async function main() {
  const [, , login, password, role = 'manager'] = process.argv;
  if (!login || !password) {
    console.error('Usage: seed:user <login> <password> [role]');
    process.exit(1);
  }

  await connectDb();
  const hash = await bcrypt.hash(password, 10);
  const users = collections.users();

  const existing = await users.findOne({ login });
  if (existing) {
    await users.updateOne({ login }, { $set: { password_hash: hash, roles: [role] } });
    logger.info({ login }, 'User updated');
  } else {
    await users.insertOne({
      login,
      password_hash: hash,
      roles: [role],
      created_at: new Date(),
    });
    logger.info({ login }, 'User created');
  }
  await closeDb();
}

main();
