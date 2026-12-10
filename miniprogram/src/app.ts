import { captureLaunch } from './launch';

App({
  onShow(options) {
    if (options.query) captureLaunch(options.query);
  }
});
