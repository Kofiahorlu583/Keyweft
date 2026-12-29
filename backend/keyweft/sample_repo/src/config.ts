// Central runtime configuration for the Acme Orders API.
export const config = {
  env: process.env.APP_ENV ?? "development",
  port: Number(process.env.PORT ?? 8080),
  logLevel: process.env.LOG_LEVEL ?? "info",
  databaseUrl: required("DATABASE_URL", process.env.DATABASE_URL),
  redisUrl: required("REDIS_URL", process.env.REDIS_URL),
  jwtSecret: required("JWT_SECRET", process.env.JWT_SECRET),
  corsOrigin: process.env.CORS_ORIGIN,
  stripe: {
    apiKey: process.env.STRIPE_API_KEY,
    webhookSecret: process.env.STRIPE_WEBHOOK_SECRET,
  },
  smtp: { host: process.env.SMTP_HOST, port: Number(process.env.SMTP_PORT ?? 1025) },
  sentryDsn: process.env.SENTRY_DSN,
  s3Bucket: process.env.S3_BUCKET,
  queueConcurrency: Number(process.env.QUEUE_CONCURRENCY ?? 4),
  features: { newCheckout: process.env.FEATURE_NEW_CHECKOUT === "true" },
};

function required(name: string, value: string | undefined): string {
  if (!value) throw new Error(`Missing required environment variable ${name}`);
  return value;
}
