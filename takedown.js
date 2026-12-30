// Site switch. While SITE_DOWN is true every page sends the visitor to down.html.
// To bring the site back, set it to false and push. Nothing else needs to change.
var SITE_DOWN = false;
if (SITE_DOWN && !/down\.html$/.test(location.pathname)) {
  location.replace('down.html');
}
