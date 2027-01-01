// Runtime checks for the OpenAPI subset in shared/openapi.json.
// shared/validate_openapi.py implements the same rules.

import rawSpec from "./openapi.json" with { type: "json" };

type JsonObject = { [key: string]: unknown };

interface Schema {
  $ref?: string;
  allOf?: Schema[];
  type?: string;
  nullable?: boolean;
  properties?: { [key: string]: Schema };
  required?: string[];
  additionalProperties?: boolean;
  items?: Schema;
  enum?: unknown[];
  minLength?: number;
  minimum?: number;
  maximum?: number;
  description?: string;
  title?: string;
  default?: unknown;
  example?: unknown;
  format?: string;
}

interface OpenApiDocument {
  paths: {
    [path: string]: {
      [method: string]: {
        requestBody?: JsonObject;
        responses: { [status: string]: JsonObject };
      };
    };
  };
}

const SCHEMA_KEYS = new Set([
  "$ref",
  "allOf",
  "type",
  "properties",
  "required",
  "additionalProperties",
  "items",
  "enum",
  "minLength",
  "minimum",
  "maximum",
  "description",
  "title",
  "default",
  "example",
  "format",
  "nullable",
]);

const spec = rawSpec as unknown as OpenApiDocument;

function pointer(document: OpenApiDocument, ref: string): unknown {
  if (!ref.startsWith("#/")) {
    throw new Error(`unsupported ref ${ref}`);
  }
  let node: unknown = document;
  for (const part of ref.slice(2).split("/")) {
    const key = part.replaceAll("~1", "/").replaceAll("~0", "~");
    if (typeof node !== "object" || node === null || !(key in node)) {
      throw new Error(`missing ref ${ref}`);
    }
    node = (node as JsonObject)[key];
  }
  return node;
}

function follow(node: unknown): JsonObject {
  let current = node;
  for (let seen = 0; seen < 20; seen += 1) {
    if (typeof current !== "object" || current === null || !("$ref" in current)) {
      if (typeof current !== "object" || current === null) {
        throw new Error("schema is not an object");
      }
      return current as JsonObject;
    }
    current = pointer(spec, (current as Schema).$ref ?? "");
  }
  throw new Error("ref is too deep");
}

function checkKeywords(schema: Schema): void {
  for (const key of Object.keys(schema)) {
    if (!SCHEMA_KEYS.has(key)) {
      throw new Error(`unsupported schema keyword ${key}`);
    }
  }
  if ("additionalProperties" in schema && schema.additionalProperties !== false) {
    throw new Error("additionalProperties must be false");
  }
  if (
    schema.type !== undefined &&
    !["object", "array", "string", "integer", "number", "boolean"].includes(schema.type)
  ) {
    throw new Error(`unsupported type ${schema.type}`);
  }
}

function enumMatch(value: unknown, choices: unknown[]): boolean {
  return choices.some((item) => typeof item === typeof value && item === value);
}

function typeError(expected: string, value: unknown): string | null {
  const ok =
    (expected === "object" &&
      typeof value === "object" &&
      value !== null &&
      !Array.isArray(value)) ||
    (expected === "array" && Array.isArray(value)) ||
    (expected === "string" && typeof value === "string") ||
    (expected === "boolean" && typeof value === "boolean") ||
    (expected === "integer" && typeof value === "number" && Number.isInteger(value)) ||
    (expected === "number" && typeof value === "number" && Number.isFinite(value));
  if (ok) {
    return null;
  }
  const article = "aeiou".includes(expected[0] ?? "") ? "an" : "a";
  return `must be ${article} ${expected}`;
}

export function validateInstance(schema: Schema, value: unknown, path = "$"): string[] {
  const resolved = follow(schema) as Schema;
  checkKeywords(resolved);
  const errors: string[] = [];
  if (resolved.allOf) {
    for (const sub of resolved.allOf) {
      errors.push(...validateInstance(sub, value, path));
    }
  }
  if (value === null && resolved.nullable === true) {
    return errors;
  }
  if (resolved.type !== undefined) {
    const problem = typeError(resolved.type, value);
    if (problem) {
      return [...errors, `${path} ${problem}`];
    }
  }
  if (resolved.enum && !enumMatch(value, resolved.enum)) {
    errors.push(`${path} is not an allowed value`);
  }
  if (resolved.type === "string" && typeof value === "string" && resolved.minLength !== undefined) {
    if (value.length < resolved.minLength) {
      errors.push(`${path} is too short`);
    }
  }
  if ((resolved.type === "integer" || resolved.type === "number") && typeof value === "number") {
    if (resolved.minimum !== undefined && value < resolved.minimum) {
      errors.push(`${path} is too small`);
    }
    if (resolved.maximum !== undefined && value > resolved.maximum) {
      errors.push(`${path} is too large`);
    }
  }
  if (resolved.type === "object" && typeof value === "object" && value !== null && !Array.isArray(value)) {
    const record = value as JsonObject;
    const properties = resolved.properties ?? {};
    if (resolved.additionalProperties === false) {
      for (const key of Object.keys(record)) {
        if (!(key in properties)) {
          errors.push(`${path}.${key} is not allowed`);
        }
      }
    }
    for (const key of resolved.required ?? []) {
      if (!(key in record)) {
        errors.push(`${path}.${key} is required`);
      }
    }
    for (const [key, sub] of Object.entries(properties)) {
      if (key in record) {
        errors.push(...validateInstance(sub, record[key], `${path}.${key}`));
      }
    }
  }
  if (resolved.type === "array" && Array.isArray(value)) {
    value.forEach((item, index) => {
      errors.push(...validateInstance(resolved.items ?? {}, item, `${path}[${index}]`));
    });
  }
  return errors;
}

function operation(path: string, method: string) {
  const methods = spec.paths[path];
  if (!methods || !methods[method.toLowerCase()]) {
    return null;
  }
  return methods[method.toLowerCase()];
}

export function validateRequest(path: string, method: string, body: unknown): string[] {
  const op = operation(path, method);
  if (!op) {
    return [`${method} ${path} is not in the OpenAPI document`];
  }
  if (!op.requestBody) {
    if (body === undefined || (typeof body === "object" && body !== null && Object.keys(body).length === 0)) {
      return [];
    }
    return ["request body is not allowed"];
  }
  const request = follow(op.requestBody);
  const content = request.content as JsonObject;
  const json = content["application/json"] as JsonObject;
  const schema = json.schema as Schema;
  return validateInstance(schema, body ?? {}, "$");
}

function isFileContent(body: unknown): boolean {
  return typeof body === "string" || body instanceof ArrayBuffer || ArrayBuffer.isView(body);
}

export function validateResponse(path: string, method: string, status: string, body: unknown): string[] {
  const op = operation(path, method);
  if (!op) {
    return [`${method} ${path} is not in the OpenAPI document`];
  }
  const response = op.responses[status];
  if (!response) {
    return [`response status ${status} is not in the OpenAPI document`];
  }
  const resolved = follow(response);
  const content = resolved.content as JsonObject;
  const json = content["application/json"] as JsonObject | undefined;
  if (!json) {
    return isFileContent(body) ? [] : [`${method} ${path} ${status} answers the bytes of a file, not JSON`];
  }
  return validateInstance(json.schema as Schema, body, "$");
}
