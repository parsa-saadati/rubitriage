CREATE TABLE product_documents (
    id text PRIMARY KEY,
    version integer NOT NULL,
    title text NOT NULL,
    url text NOT NULL,
    body text NOT NULL
);
