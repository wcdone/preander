import { MongoClient, type Db } from 'mongodb';
import { config } from './config.js';
import { logger } from './logger.js';

let client: MongoClient | null = null;
let db: Db | null = null;

export async function connectDb(): Promise<Db> {
  if (db) return db;
  client = new MongoClient(config.mongo.uri, {
    maxPoolSize: 20,
    serverSelectionTimeoutMS: 10000,
  });
  await client.connect();
  db = client.db(config.mongo.db);
  logger.info({ uri: config.mongo.uri, db: config.mongo.db }, 'MongoDB connected');
  return db;
}

export function getDb(): Db {
  if (!db) throw new Error('MongoDB not connected. Call connectDb() first.');
  return db;
}

export async function closeDb(): Promise<void> {
  if (client) {
    await client.close();
    client = null;
    db = null;
  }
}

export const collections = {
  requests: () => getDb().collection('requests'),
  logs: () => getDb().collection('logs'),
  users: () => getDb().collection('users'),
};
