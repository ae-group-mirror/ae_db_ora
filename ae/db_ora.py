"""
Oracle database access API
==========================
"""
import datetime
from typing import Any

import oracledb

from ae.db_core import DbBase                                       # type: ignore


__version__ = '0.4.10'


class OraDb(DbBase):
    """ Oracle database class, based on :class:`~.db_core.DbBase` """
    conn: oracledb.Connection | None = None

    def connect(self) -> str:
        """ connect this instance to the database driver. """
        self.error_message = ""

        conn_args = self.connect_params()
        user = conn_args.get('user')
        password = conn_args.get('password')
        dsn: str = conn_args.get('dsn', "")
        if dsn == "":
            make_dsn_args = {_k: _v for _k, _v in conn_args.items() if _k.lower() not in ('user', 'password')}
            params = oracledb.ConnectParams(**make_dsn_args)
            dsn = params.get_connect_string()
        elif dsn.count(':') == 1:
            host, rest = dsn.split(':', maxsplit=1)
            if dsn.count('/@') == 1:                    # old style format with service id == host:port/@SID
                port, service = rest.split('/@', maxsplit=1)
            elif dsn.count('/') == 1:                   # old style format with service name == host:port/service_name
                port, service = rest.split('/', maxsplit=1)
            else:
                self.error_message = f"{dsn=} has unknown or incomplete service id/name format"
                return self.error_message
            # noinspection PyTypeChecker
            params = oracledb.ConnectParams(host=host, port=port, service_name=service)  # oracledb converts port str
            dsn = params.get_connect_string()

        name_space = "CLIENTCONTEXT"  # fetch in Oracle with SELECT SYS_CONTEXT(NAMESPACE, "APP") FROM DUAL
        app_ctx = [(name_space, "APP", self.main_app.app_name if self.main_app else 'db-ora-default-app-name'),
                   (name_space, "LANG", "Python"),
                   (name_space, "MOD", "ae.db_ora")]

        try:
            self.conn = oracledb.connect(dsn=dsn, user=user, password=password, appcontext=app_ctx)

            # clientversion() is only available in thick mode; thin mode has no Oracle Client
            client_ver = oracledb.clientversion() if not oracledb.is_thin_mode() else "thin-mode"
            self.dpo(f"{self}.connect(): connected client version {client_ver}/{oracledb.apilevel}")
        except Exception as exc:            # pylint: disable=broad-exception-caught
            self.error_message = f"connect() {exc=} for {self}"
        else:
            self.create_cursor()

        return self.error_message

    def prepare_ref_param(self, value: datetime.datetime | int | float | str) -> Any | None:
        """ prepare special Oracle reference parameter.

        :param value:           the input value passed into the reference parameter of the called stored procedure.
        :return:                a handle to the reference variable, or `None` if an error occurred.
        """
        if isinstance(value, datetime.datetime):    # also True if value is datetime.date because inherits from datetime
            ora_type = oracledb.DB_TYPE_TIMESTAMP
        elif isinstance(value, (int, float)):
            ora_type = oracledb.DB_TYPE_NUMBER
        else:                                       # if isinstance(value, str):
            ora_type = oracledb.DB_TYPE_VARCHAR
            value = str(value)

        try:
            assert self.curs is not None, "cursor is not initialized"
            ref_var = self.curs.var(ora_type)
            self.set_value(ref_var, value)
            self.dpo(f"prepare_ref_param({value=}) created reference parameter {ref_var=} of type {ora_type=}")
        except Exception as exc:            # pylint: disable=broad-exception-caught
            self.error_message = f"prepare_ref_param({value=}) {exc=} for {self=} {ora_type=}"
            self.po(self.error_message)
            return None

        return ref_var

    @staticmethod
    def get_value(variable) -> Any:
        """ get output value from a reference variable passed into a stored procedure.

        :param variable:        handle to a reference variable.
        :return:                output value of the reference variable.
        """
        return variable.getvalue()

    @staticmethod
    def set_value(variable: Any, value: datetime.datetime | int | float | str):
        """ set the input value of a reference variable to pass into a stored procedure.

        :param variable:        handle to the reference variable to set.
        :param value:           value to set as input value of the reference variable.
        """
        variable.setvalue(0, value)
