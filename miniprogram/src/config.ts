interface ClientConfig {
  environment: 'local' | 'trial' | 'production';
  apiBaseUrl: string;
}

const config: ClientConfig = {
  environment: 'local',
  apiBaseUrl: 'http://127.0.0.1:8000'
};

export = config;
