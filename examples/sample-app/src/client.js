const region = process.env.AWS_REGION || "us-east-1";
const bucket = process.env["ASSET_BUCKET"];
const flag = process.env['FEATURE_FLAG'] ?? "off";

// process.env.FROM_COMMENT
const sample = "process.env.FROM_STRING";

export { bucket, flag, region, sample };
