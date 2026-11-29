export const API_URL = (import.meta.env.VITE_API_URL || 'http://localhost:8081').replace(/\/$/, '');
export const AUTH_URL = API_URL;
export const AUTH_APP_ID = 'exo-gui';
export const PRODUCT_NAME = 'Exo GUI';
export const EXO_PERMISSIONS = ['live', 'historical', 'commands'] as const;
