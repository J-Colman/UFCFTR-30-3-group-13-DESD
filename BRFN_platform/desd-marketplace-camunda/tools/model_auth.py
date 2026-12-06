"""Generates camunda/bpmn/auth-customer.bpmn - the process called by F1's
'Authenticate Customer' call activity (processId process-auth-customer).
It only uses the group's forms: form-login-or-signup, form-login, form-signup."""
from bpmn_builder import Model, job, user_task, error_def

m = Model("Definitions_auth_customer", "process-auth-customer", "Authenticate Customer",
          "Authenticate Customer", version="8.10.0")
m.main_pool = (150, 80, 1200, 480)
m.lanes = [dict(id="lane-auth-customer", name="Customer", bounds=(180, 80, 1170, 240)),
           dict(id="lane-auth-platform", name="Marketplace Platform", bounds=(180, 320, 1170, 240))]
m.errors = [("Error_0pnkihc", "Auth Failed", "AUTH_FAILED")]
C, P = "lane-auth-customer", "lane-auth-platform"
m.add("start-auth", "start", "Login required", 220, 140, C)
m.add("login-or-signup", "user", "Login or Sign Up", 330, 140, C, ext=user_task("form-login-or-signup"))
m.add("gw-account", "xor", "Account?", 470, 140, C)
m.add("gw-merge-login", "xor", None, 570, 140, C)
m.add("log-in", "user", "Log In", 690, 140, C, ext=user_task("form-login"))
m.add("sign-up", "user", "Sign Up", 690, 255, C, ext=user_task("form-signup"))
m.add("check-credentials", "service", "Check Credentials", 850, 375, P, ext=job("job-check-credentials"))
m.add("create-account", "service", "Create Account", 850, 470, P, ext=job("job-create-account"))
m.add("gw-merge-result", "xor", None, 990, 375, P)
m.add("gw-authenticated", "xor", "Authenticated?", 1090, 375, P, label=(1060, 340, 75, 14))
m.add("end-authenticated", "end", "Customer authenticated", 1200, 375, P, color="green")
m.add("gw-attempts", "xor", "Attempts left?", 1090, 470, P, label=(1120, 495, 75, 14))
m.add("end-auth-failed", "end", "Auth Failed", 1200, 470, P, color="red", inner=error_def("Error_0pnkihc"))

n = m.nodes
F = m.flow
F("flow-start-auth", "start-auth", "login-or-signup", [n["start-auth"].r(), n["login-or-signup"].l()])
F("flow-login-or-signup", "login-or-signup", "gw-account", [n["login-or-signup"].r(), n["gw-account"].l()])
F("flow-account-existing", "gw-account", "gw-merge-login", [n["gw-account"].r(), n["gw-merge-login"].l()],
  name="Existing", default=True, label=(495, 120))
F("flow-account-new", "gw-account", "sign-up", [n["gw-account"].b(), (470, 255), n["sign-up"].l()],
  name="New", cond='=accountChoice = "new"', label=(478, 235))
F("flow-merge-login", "gw-merge-login", "log-in", [n["gw-merge-login"].r(), n["log-in"].l()])
F("flow-log-in", "log-in", "check-credentials", [n["log-in"].r(), (850, 140), n["check-credentials"].t()])
F("flow-sign-up", "sign-up", "create-account", [n["sign-up"].r(), (780, 255), (780, 470), n["create-account"].l()])
F("flow-verify", "check-credentials", "gw-merge-result", [n["check-credentials"].r(), n["gw-merge-result"].l()])
F("flow-create-account", "create-account", "gw-merge-result",
  [n["create-account"].r(), (990, 470), n["gw-merge-result"].b()])
F("flow-merge-result", "gw-merge-result", "gw-authenticated", [n["gw-merge-result"].r(), n["gw-authenticated"].l()])
F("flow-authenticated-yes", "gw-authenticated", "end-authenticated",
  [n["gw-authenticated"].r(), n["end-authenticated"].l()], name="Yes", cond="=loggedIn = true", color="green")
F("flow-authenticated-no", "gw-authenticated", "gw-attempts", [n["gw-authenticated"].b(), n["gw-attempts"].t()],
  name="No", default=True, label=(1098, 410))
F("flow-attempts-yes", "gw-attempts", "gw-merge-login",
  [n["gw-attempts"].b(), (1090, 545), (570, 545), n["gw-merge-login"].b()], name="Yes",
  cond="=loginAttempts < 3", label=(1098, 520))
F("flow-attempts-no", "gw-attempts", "end-auth-failed", [n["gw-attempts"].r(), n["end-auth-failed"].l()],
  name="No", default=True, color="red")

if __name__ == "__main__":
    import sys
    open(sys.argv[1], "w").write(m.to_xml())
